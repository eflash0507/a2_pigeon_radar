import io
import struct
import wave
import sys
import threading
import time
import unittest
from pathlib import Path
from contextlib import redirect_stderr
from unittest.mock import patch
from types import SimpleNamespace

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radar_service import ALERT_FLAGS, ALERT_SOUNDS, IncompatibleProtocol, OutputPump, RadarService, play_windows_sound
from player_protocol import ProtocolError
from packet_stream import PacketPipeline, RecordError
from interface_selection import SelectionError
from npcap_capture import CaptureError
from backend.tests.test_packet_stream import clocks, frame, ipv4


class EmptyCapture:
    linktype = 101

    def __init__(self):
        self.closed = False

    def next_packet(self):
        return None

    def close(self):
        self.closed = True


class FakeNpcap:
    opened = []

    def interfaces(self):
        return [{'id': 'test-device', 'name': 'Test adapter'}]

    def open_live(self, device):
        capture = EmptyCapture()
        self.opened.append(capture)
        return capture


class EmptyPipeline:
    def __init__(self, **callbacks):
        self.callbacks = callbacks

    def tick(self, timestamp):
        pass


class ServiceTests(unittest.TestCase):
    def setUp(self):
        self.messages = []
        self.sounds = []
        FakeNpcap.opened = []
        self.service = RadarService(
            self.messages.append, FakeNpcap, EmptyPipeline,
            play_sound=lambda sound, flags: self.sounds.append((sound, flags)),
        )
        self.service.initialize()

    def tearDown(self):
        self.service.close()

    def record_event(self, event, flow='a', service=None):
        service = service or self.service
        with patch('radar_service.decode_player_record', return_value=event):
            service._record(flow, '45 36', b'', 0)

    @staticmethod
    def contact(entity=1, faction=1, name='Contact'):
        return {
            'type': 'upsert', 'entityId': entity, 'name': name,
            'factionCode': faction, 'classCode': 22, 'classKey': 'elementalist',
        }

    def test_audio_only_for_new_known_admission_and_return_after_removal(self):
        self.record_event(self.contact(1, 1))
        self.record_event(self.contact(2, 2))
        self.record_event(self.contact(1, 1))
        self.record_event(self.contact(1, 1, name='Renamed'))
        self.assertEqual(self.sounds, [
            (ALERT_SOUNDS[1], ALERT_FLAGS), (ALERT_SOUNDS[2], ALERT_FLAGS),
        ])
        self.record_event({'type': 'remove', 'entityId': 1})
        self.assertEqual(len(self.sounds), 2)
        self.record_event(self.contact(1, 1))
        self.assertEqual(self.sounds, [
            (ALERT_SOUNDS[1], 0x20003), (ALERT_SOUNDS[2], 0x20003),
            (ALERT_SOUNDS[1], 0x20003),
        ])
        self.assertEqual(len(self.service.roster.snapshot()), 2)

    def test_sound_settings_ack_is_idempotent_and_defaults_remain_enabled(self):
        command = {'command': 'sound_settings', 'elyEnabled': True, 'asmoEnabled': True}
        for _ in range(2):
            self.service.command(command)
            self.assertEqual(self.messages[-1], {
                'type': 'sound_settings', 'elyEnabled': True, 'asmoEnabled': True,
            })
        self.assertEqual(self.sounds, [])
        self.assertEqual(len([m for m in self.messages if m['type'] == 'sound_settings']), 2)
        self.record_event(self.contact(1, 1))
        self.record_event(self.contact(2, 2))
        self.assertEqual(self.sounds, [
            (ALERT_SOUNDS[1], ALERT_FLAGS), (ALERT_SOUNDS[2], ALERT_FLAGS),
        ])

    def test_sound_settings_four_modes_preserve_all_admissions(self):
        for index, (ely, asmo) in enumerate(((True, True), (False, True), (True, False), (False, False))):
            with self.subTest(ely=ely, asmo=asmo):
                self.service.command({'command': 'sound_settings', 'elyEnabled': ely, 'asmoEnabled': asmo})
                self.sounds.clear()  # A previous mode may have cancelled its last sound.
                self.record_event(self.contact(index * 2 + 1, 1))
                self.record_event(self.contact(index * 2 + 2, 2))
                expected = [(ALERT_SOUNDS[faction], ALERT_FLAGS)
                            for faction, enabled in ((1, ely), (2, asmo)) if enabled]
                self.assertEqual(self.sounds, expected)
                self.assertEqual(len(self.service.roster.snapshot()), (index + 1) * 2)

    def test_direct_sound_helper_tracks_faction_and_obeys_muting(self):
        self.assertTrue(self.service._sound(ALERT_SOUNDS[1], ALERT_FLAGS))
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.assertFalse(self.service._sound(ALERT_SOUNDS[1], ALERT_FLAGS))
        self.assertTrue(self.service._sound(ALERT_SOUNDS[2], ALERT_FLAGS))
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.assertEqual(self.sounds, [
            (ALERT_SOUNDS[1], ALERT_FLAGS), (None, 0), (ALERT_SOUNDS[2], ALERT_FLAGS),
        ])

    def test_mute_only_cancels_the_matching_last_successful_sound_before_ack(self):
        order = []
        self.service.play_sound = lambda sound, flags: order.append(('sound', sound, flags))
        self.service.emit = lambda message: order.append(('message', message))
        self.record_event(self.contact(1, 1))
        order.clear()
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.assertEqual(order, [
            ('sound', None, 0),
            ('message', {'type': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True}),
        ])
        order.clear()
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.assertEqual(len(order), 1)  # Idempotent ack; no repeated cancellation.
        self.record_event(self.contact(2, 2))
        order.clear()
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.assertEqual(order, [
            ('message', {'type': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True}),
        ])
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': False})
        self.assertEqual(order[-2:], [
            ('sound', None, 0),
            ('message', {'type': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': False}),
        ])
        self.assertEqual(len(self.service.roster.snapshot()), 2)

    def test_unmute_has_no_catchup_and_only_a_new_admission_can_alert(self):
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.record_event(self.contact(1, 1))
        self.service.command({'command': 'sound_settings', 'elyEnabled': True, 'asmoEnabled': True})
        self.record_event(self.contact(1, 1))
        self.assertEqual(self.sounds, [])
        self.assertTrue(self.service.roster.contains('a', 1))
        self.record_event({'type': 'remove', 'entityId': 1})
        self.record_event(self.contact(1, 1))
        self.assertEqual(self.sounds, [(ALERT_SOUNDS[1], ALERT_FLAGS)])

    def test_invalid_sound_settings_never_apply_a_partial_change_or_ack(self):
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.messages.clear()
        for values in (
            {'elyEnabled': True}, {'asmoEnabled': False},
            {'elyEnabled': True, 'asmoEnabled': 0},
            {'elyEnabled': 1, 'asmoEnabled': False},
            {'elyEnabled': 'false', 'asmoEnabled': False},
            {'elyEnabled': None, 'asmoEnabled': False},
            {'elyEnabled': [], 'asmoEnabled': False},
        ):
            self.service.command({'command': 'sound_settings', **values})
        self.assertEqual(self.service._sound_enabled, {1: False, 2: True})
        self.assertFalse(any(m['type'] == 'sound_settings' for m in self.messages))
        self.assertTrue(any(m.get('code') == 'invalid_command' for m in self.messages))
        self.record_event(self.contact(1, 1))
        self.record_event(self.contact(2, 2))
        self.assertEqual(self.sounds, [(ALERT_SOUNDS[2], ALERT_FLAGS)])

    def test_sound_settings_survive_resets_stop_and_start(self):
        self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.service._reset('missing', 'tcp_reset')
        self.record_event({'type': 'self', 'entityId': 99})
        self.service.stop()
        self.service.start('test-device')
        self.assertEqual(self.service._sound_enabled, {1: False, 2: True})
        self.record_event(self.contact(1, 1))
        self.record_event(self.contact(2, 2))
        self.assertEqual([call for call in self.sounds if call[0] is not None], [
            (ALERT_SOUNDS[2], ALERT_FLAGS),
        ])

    def test_failed_launch_does_not_replace_the_last_successful_faction(self):
        calls = []

        def selective_failure(sound, flags):
            calls.append((sound, flags))
            if sound == ALERT_SOUNDS[2]:
                raise RuntimeError('simulated unavailable audio')

        self.service.play_sound = selective_failure
        with redirect_stderr(io.StringIO()) as diagnostic:
            self.record_event(self.contact(1, 1))
            self.record_event(self.contact(2, 2))
            self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        self.assertEqual(calls, [
            (ALERT_SOUNDS[1], ALERT_FLAGS), (ALERT_SOUNDS[2], ALERT_FLAGS), (None, 0),
        ])
        self.assertEqual(diagnostic.getvalue(), 'radar: audio output unavailable\n')
        self.assertFalse(any(m.get('status') == 'error' for m in self.messages))
        self.assertEqual(len(self.service.roster.snapshot()), 2)

    def test_mute_waits_for_inflight_launch_then_cancels_before_ack(self):
        entered = threading.Event()
        release = threading.Event()
        mute_started = threading.Event()
        order = []
        timeouts = []

        def blocked_audio(sound, flags):
            order.append(('sound', sound, flags))
            if sound is not None:
                entered.set()
                if not release.wait(2):
                    timeouts.append('audio release')

        def emit(message):
            if message['type'] == 'sound_settings':
                order.append(('ack', message))

        def mute():
            mute_started.set()
            self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})

        self.service.play_sound = blocked_audio
        self.service.emit = emit
        arrival = threading.Thread(target=lambda: self.record_event(self.contact(1, 1)), daemon=True)
        muting = threading.Thread(target=mute, daemon=True)
        try:
            arrival.start()
            self.assertTrue(entered.wait(1))
            muting.start()
            self.assertTrue(mute_started.wait(1))
            self.assertEqual(order, [('sound', ALERT_SOUNDS[1], ALERT_FLAGS)])
        finally:
            release.set()
            arrival.join(2)
            if muting.ident is not None:
                muting.join(2)
        self.assertFalse(arrival.is_alive())
        self.assertFalse(muting.is_alive())
        self.assertEqual(timeouts, [])
        self.assertEqual(order, [
            ('sound', ALERT_SOUNDS[1], ALERT_FLAGS), ('sound', None, 0),
            ('ack', {'type': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True}),
        ])

    def test_mute_before_pending_alert_prevents_its_launch(self):
        admitted = threading.Event()
        release = threading.Event()
        timeouts = []

        def emit(message):
            self.messages.append(message)
            if message['type'] == 'snapshot' and message['players']:
                admitted.set()
                if not release.wait(2):
                    timeouts.append('snapshot release')

        self.service.emit = emit
        arrival = threading.Thread(target=lambda: self.record_event(self.contact(1, 1)), daemon=True)
        try:
            arrival.start()
            self.assertTrue(admitted.wait(1))
            self.service.command({'command': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
            self.assertEqual(self.messages[-1]['type'], 'sound_settings')
        finally:
            release.set()
            arrival.join(2)
        self.assertFalse(arrival.is_alive())
        self.assertEqual(timeouts, [])
        self.assertEqual(self.sounds, [])
        self.assertTrue(self.service.roster.contains('a', 1))

    def test_faction_paths_are_distinct_absolute_files_with_no_alias_fallback(self):
        directory = Path(__file__).resolve().parents[1] / 'sounds'
        self.assertEqual(ALERT_SOUNDS, {
            1: str(directory / 'ely_appearance.wav'),
            2: str(directory / 'asmo_appearance.wav'),
        })
        self.assertEqual(ALERT_FLAGS, 0x20003)
        for path in ALERT_SOUNDS.values():
            self.assertTrue(Path(path).is_absolute())
            self.assertTrue(Path(path).is_file())
        self.assertNotEqual(
            Path(ALERT_SOUNDS[1]).read_bytes(), Path(ALERT_SOUNDS[2]).read_bytes(),
        )
        self.record_event(self.contact(1, 1))
        self.record_event(self.contact(2, 2))
        self.assertEqual([Path(sound).name for sound, flags in self.sounds], [
            'ely_appearance.wav', 'asmo_appearance.wav',
        ])

    def test_audio_resources_have_bounded_pcm_format_patterns_and_fades(self):
        decoded = {}
        # Durations rounded to nearest sample, half up: 90ms=1985, 60ms=1323.
        # Ely totals 5293/22050=240.045ms; Asmo is exactly 160ms (3528 frames).
        for faction, expected_frames in ((1, 5293), (2, 3528)):
            with wave.open(ALERT_SOUNDS[faction], 'rb') as wav:
                self.assertEqual(wav.getnchannels(), 1)
                self.assertEqual(wav.getsampwidth(), 2)
                self.assertEqual(wav.getframerate(), 22050)
                self.assertEqual(wav.getcomptype(), 'NONE')
                self.assertEqual(wav.getnframes(), expected_frames)
                samples = struct.unpack('<' + str(expected_frames) + 'h', wav.readframes(expected_frames))
            decoded[faction] = samples
            peak = max(abs(value) for value in samples)
            self.assertGreaterEqual(peak, 5800)
            self.assertLessEqual(peak, 5899)  # 18% of 32767, rounded to one PCM unit.
        ely = decoded[1]
        self.assertEqual(ely[:1985], ely[3308:])
        self.assertEqual(set(ely[1985:3308]), {0})
        for segment in (ely[:1985], ely[3308:], decoded[2]):
            self.assertEqual(segment[0], 0)
            self.assertEqual(segment[-1], 0)
            self.assertLess(max(abs(value) for value in segment[:10]), 600)
            self.assertLess(max(abs(value) for value in segment[-10:]), 600)
        # Frequency from positive zero crossings, independently of the generator.
        for samples, frequency in ((ely[:1985], 1100), (decoded[2], 550)):
            crossings = []
            for i in range(110, len(samples) - 111):
                if samples[i] <= 0 < samples[i + 1]:
                    crossings.append(i - samples[i] / (samples[i + 1] - samples[i]))
            measured = (len(crossings) - 1) * 22050 / (crossings[-1] - crossings[0])
            self.assertAlmostEqual(measured, frequency, delta=0.1)

    def test_missing_resource_never_retries_with_a_system_alias(self):
        missing = str(Path(__file__).resolve().parents[1] / 'sounds' / 'absent_test_sound.wav')
        self.assertFalse(Path(missing).exists())
        calls = []

        def unavailable_file(sound, flags):
            calls.append((sound, flags))
            if sound is not None:
                raise RuntimeError('missing wave')

        service = RadarService(self.messages.append, play_sound=play_windows_sound)
        try:
            with patch.dict(sys.modules, {'winsound': SimpleNamespace(PlaySound=unavailable_file)}):
                with patch.dict(ALERT_SOUNDS, {1: missing}), redirect_stderr(io.StringIO()) as diagnostic:
                    self.record_event(self.contact(1), service=service)
                    self.assertTrue(service.roster.contains('a', 1))
                    self.assertEqual(calls, [(missing, 0x20003)])
                    self.assertEqual(diagnostic.getvalue(), 'radar: audio output unavailable\n')
                    service.close()
                self.assertEqual(calls[-1], (None, 0))
        finally:
            # Idempotent close: it cannot invoke the real Windows API here.
            service.closed = True

    def test_self_unknown_and_unrelated_events_do_not_alert(self):
        self.record_event({'type': 'self', 'entityId': 1})
        self.record_event(self.contact(1))
        self.record_event(self.contact(2, faction=99))
        # Learning a known faction for an already present contact is no new arrival.
        self.record_event(self.contact(2, faction=1))
        self.record_event(None)
        self.assertEqual(self.sounds, [(None, 0)])
        self.assertFalse(self.service.roster.contains('a', 1))
        self.assertTrue(self.service.roster.contains('a', 2))

    def test_audio_covers_independent_flows_and_contacts_above_visual_limit(self):
        threads_before = {thread.ident for thread in threading.enumerate()}
        self.record_event(self.contact(1), flow='a')
        self.record_event(self.contact(1), flow='b')
        for entity in range(2, 25):
            self.record_event(self.contact(entity))
            self.assertEqual(len(self.sounds), entity + 1)
        self.record_event(self.contact(1))
        self.assertEqual(len(self.sounds), 25)
        self.assertEqual(len(self.service.roster.snapshot()), 25)
        self.assertEqual({thread.ident for thread in threading.enumerate()}, threads_before)
        self.assertIsNone(self.service.worker)

    def test_short_lived_addition_alerts_even_when_snapshots_are_coalesced(self):
        latest = {}
        sounds = []
        service = RadarService(
            lambda message: latest.update({message['type']: message}),
            play_sound=lambda sound, flags: sounds.append((sound, flags)),
        )
        try:
            self.record_event(self.contact(1), service=service)
            self.record_event({'type': 'remove', 'entityId': 1}, service=service)
            self.record_event(self.contact(2), service=service)
            self.assertEqual([x['entityId'] for x in latest['snapshot']['players']], [2])
            self.assertEqual(sounds, [(ALERT_SOUNDS[1], ALERT_FLAGS)] * 2)
        finally:
            service.close()

    def test_reset_and_every_own_identity_cancel_audio_even_when_empty(self):
        self.record_event({'type': 'reset', 'reason': 'map_preparation'})
        self.record_event({'type': 'reset', 'reason': 'map_preparation'})
        self.record_event({'type': 'self', 'entityId': 1})
        self.record_event({'type': 'self', 'entityId': 2})
        self.service._reset('missing', 'tcp_reset')
        self.assertEqual(self.sounds, [(None, 0)] * 5)
        self.record_event(self.contact(3))
        self.service._reset('a', 'sequence_gap')
        self.record_event(self.contact(3))
        self.assertEqual(self.sounds[-3:], [
            (ALERT_SOUNDS[1], ALERT_FLAGS), (None, 0), (ALERT_SOUNDS[1], ALERT_FLAGS),
        ])

    def test_audio_failure_is_bounded_and_never_a_protocol_failure(self):
        def failed_audio(sound, flags):
            raise RuntimeError('private identity must not enter the diagnostic')

        self.service.play_sound = failed_audio
        diagnostic = io.StringIO()
        with redirect_stderr(diagnostic):
            self.record_event(self.contact(1))
            self.record_event(self.contact(2))
            self.assertEqual(len(self.service.roster.snapshot()), 2)
            self.assertFalse(any(message.get('status') == 'error' for message in self.messages))
            self.service.stop()
        self.assertEqual(diagnostic.getvalue(), 'radar: audio output unavailable\n')
        self.assertEqual(self.messages[-1]['status'], 'stopped')

    def test_protocol_failure_cancels_audio_and_only_resets_affected_flow(self):
        self.record_event(self.contact(1), flow='a')
        self.record_event(self.contact(2), flow='b')
        with patch('radar_service.decode_player_record', side_effect=ProtocolError('malformed')):
            with self.assertRaisesRegex(RecordError, 'aion_protocol_error'):
                self.service._record('a', '45 36', b'', 0)
        # PacketPipeline owns discarding the failed TCP generation.
        self.service._reset('a', 'aion_protocol_error')
        self.assertEqual(self.sounds[-1], (None, 0))
        self.assertFalse(self.service.roster.contains('a', 1))
        self.assertTrue(self.service.roster.contains('b', 2))
        self.assertEqual(self.messages[-1]['code'], 'aion_protocol_error')
        self.assertEqual(self.messages[-1]['status'], 'syncing')

    def test_reviewed_identity_variants_keep_self_excluded_and_capture_valid(self):
        def body(entity, faction, own=False, name='Contact'):
            encoded = name.encode('utf8')
            prefix = bytes([entity]) + struct.pack('<I', 0)
            prefix += bytes([0x3f if own else 0x17, len(encoded)]) + encoded
            if own:
                return prefix + struct.pack('<HIBI', 2312, 24, faction, 45)
            return prefix + struct.pack('<IBBB', 24, faction, 1, faction) + b'raw-tail'

        self.service._record('a', '33 36', body(33, 2, own=True), 0)
        self.service._record('a', '45 36', body(33, 2), 1)
        self.service._record('a', '45 36', body(34, 1), 2)
        self.service._record('a', '45 36', body(35, 2), 3)
        self.service._record('a', '45 36', body(34, 1, name='Updated'), 4)
        contacts = self.service.roster.snapshot()
        self.assertEqual({p['entityId']: p['factionCode'] for p in contacts}, {34: 1, 35: 2})
        self.assertEqual(self.sounds, [
            (None, 0), (ALERT_SOUNDS[1], ALERT_FLAGS), (ALERT_SOUNDS[2], ALERT_FLAGS),
        ])
        self.assertFalse(any(m.get('status') == 'error' for m in self.messages))
        self.service._record('a', '47 36', bytes([34, 1, 0]), 5)
        self.assertEqual([p['entityId'] for p in self.service.roster.snapshot()], [35])

    def test_capture_failure_cancels_audio_and_preserves_error_reporting(self):
        class BrokenNpcap(FakeNpcap):
            def open_live(self, device):
                raise OSError('capture unavailable')

        self.service.capture_factory = BrokenNpcap
        self.record_event(self.contact(1))
        self.service._capture('test-device')
        self.assertEqual(self.sounds[-1], (None, 0))
        self.assertEqual(self.service.roster.snapshot(), [])
        self.assertEqual(self.messages[-1]['code'], 'capture_failed')

    def test_auto_command_starts_only_after_request_and_has_no_implicit_device(self):
        self.service.interfaces()
        self.assertEqual(FakeNpcap.opened, [])
        with patch('radar_service.select_interface', side_effect=SelectionError('auto_no_match')) as select:
            self.service.command({'command': 'start', 'auto': True})
            self.service.worker.join(1)
            self.assertFalse(self.service.worker.is_alive())
            self.assertEqual(select.call_count, 1)
        self.assertIn({'type': 'status', 'status': 'waiting', 'code': 'auto_detecting'}, self.messages)
        self.assertEqual(self.messages[-1], {'type': 'status', 'status': 'stopped', 'code': 'auto_no_match'})
        self.assertEqual(FakeNpcap.opened, [])

    def test_auto_and_explicit_device_are_not_accepted_together(self):
        for value in (
            {'auto': True, 'device': 'test-device'}, {'auto': 1},
            {'auto': 'true'}, {'device': 'test-device\0'},
        ):
            self.service.command({'command': 'start', **value})
            self.assertEqual(self.messages[-1]['code'], 'invalid_command')
        self.assertIsNone(self.service.worker)

    def test_selected_device_is_reported_only_after_aion_synchronization(self):
        self.service.device = 'test-device'
        self.service._sync('flow')
        self.assertEqual(self.messages[-1], {
            'type': 'status', 'status': 'capturing', 'device': 'test-device',
        })

    def test_format_failures_have_a_budget_and_silence_does_not_restore_it(self):
        for i in range(2):
            self.service._reset('flow', 'aion_protocol_error')
            self.service._sync('flow')
        self.assertEqual(self.service._format_failures, 2)
        with self.assertRaises(IncompatibleProtocol):
            self.service._reset('flow', 'aion_protocol_error')
        self.assertEqual(self.service._format_failures, 3)

    def test_received_valid_record_after_stable_interval_restores_format_budget(self):
        now = [1.0]
        self.service._monotonic = lambda: now[0]
        self.service._reset('a', 'aion_protocol_error')
        self.service._sync('a')
        now[0] = 100.0  # Silence by itself performs no state change.
        self.assertEqual(self.service._format_failures, 1)
        self.record_event(None)
        self.assertEqual(self.service._format_failures, 0)
        self.service._reset('a', 'aion_protocol_error')
        self.assertEqual(self.service._format_failures, 1)

    def test_internal_decoder_bug_is_not_relabelled_as_an_unknown_aion_record(self):
        with patch('radar_service.decode_player_record', side_effect=RuntimeError('bug')):
            with self.assertRaisesRegex(RuntimeError, 'bug'):
                self.service._record('a', '45 36', b'', 0)
        self.assertEqual(self.service._format_failures, 0)

    def test_remaining_healthy_flow_restores_budget_without_new_sync(self):
        now = [1.0]
        self.service._monotonic = lambda: now[0]
        self.service._sync('a')
        self.service._sync('b')
        self.service._reset('a', 'aion_protocol_error')
        now[0] = 100.0
        self.record_event(None, flow='b')
        self.assertEqual(self.service._format_failures, 1)
        now[0] = 129.0
        self.record_event(None, flow='b')
        self.assertEqual(self.service._format_failures, 1)
        now[0] = 130.0
        self.record_event(None, flow='b')
        self.assertEqual(self.service._format_failures, 0)

    def test_capture_permission_is_not_relabelled_as_transient_failure(self):
        class DeniedNpcap(FakeNpcap):
            def open_live(self, device):
                raise CaptureError('denied', 'capture_permission')
        self.service.capture_factory = DeniedNpcap
        self.service._capture('test-device')
        self.assertEqual(self.messages[-1]['code'], 'capture_permission')

    @staticmethod
    def wire_contact(entity=34, name='Contact', faction=1):
        encoded = name.encode('utf8')
        return (bytes([entity]) + struct.pack('<I', 0)
                + bytes([0x17, len(encoded)]) + encoded
                + struct.pack('<IBBB', 24, faction, 1, faction) + b'raw-tail')

    def test_real_transport_keeps_healthy_flow_and_recovers_rejected_identity(self):
        pipeline = PacketPipeline(self.service._record, self.service._reset, self.service._sync)
        a = clocks() + frame('45 36', self.wire_contact(name='A'))
        b = clocks() + frame('45 36', self.wire_contact(name='B'))
        pipeline.feed(ipv4(a), 101, 1)
        packet_b = bytearray(ipv4(b))
        struct.pack_into('!H', packet_b, 22, 50001)
        pipeline.feed(packet_b, 101, 1)
        self.assertEqual(len(self.service.roster.snapshot()), 2)
        invalid = frame('45 36', b'')
        pipeline.feed(ipv4(invalid, seq=100 + len(a)), 101, 2)
        self.assertEqual([x['name'] for x in self.service.roster.snapshot()], ['B'])
        self.assertEqual(self.messages[-1], {'type': 'status', 'status': 'syncing', 'code': 'aion_protocol_error'})
        fresh = clocks(base=1_796_000_001_000) + frame('45 36', self.wire_contact(name='A2'))
        pipeline.feed(ipv4(fresh, seq=100 + len(a) + len(invalid)), 101, 3)
        self.assertEqual({x['name'] for x in self.service.roster.snapshot()}, {'B', 'A2'})
        self.assertFalse(any(x.get('status') == 'error' for x in self.messages))
        self.assertEqual(len([s for s, _ in self.sounds if s is not None]), 3)

    def test_three_incompatible_records_stop_and_close_capture_without_restart(self):
        packets = []
        for i in range(3):
            data = clocks(base=1_796_000_000_000 + i * 1000) + frame('45 36', b'')
            packets.append((float(i + 1), ipv4(data, seq=100 + 10000 * i)))

        class BadCapture(EmptyCapture):
            def next_packet(self):
                return packets.pop(0) if packets else None

        handle = BadCapture()

        class BadNpcap(FakeNpcap):
            def open_live(self, device):
                return handle

        self.service.capture_factory = BadNpcap
        self.service.pipeline_factory = PacketPipeline
        self.service.start('test-device')
        self.service.worker.join(1)
        self.assertFalse(self.service.worker.is_alive())
        self.assertTrue(handle.closed)
        self.assertEqual(self.messages[-1], {'type': 'status', 'status': 'stopped', 'code': 'aion_protocol_incompatible'})
        self.assertEqual(self.service.roster.snapshot(), [])

    def test_auto_service_preserves_initial_appearance_and_reuses_winning_handle(self):
        packets = [(time.time(), ipv4(frame('45 36', self.wire_contact()) + clocks()))]
        seen = threading.Event()

        def sound(value, flags):
            self.sounds.append((value, flags))
            if value is not None:
                seen.set()

        class AutoCapture(EmptyCapture):
            def next_packet(self):
                return packets.pop(0) if packets else None

        opened = []

        class AutoNpcap(FakeNpcap):
            def open_live(self, device):
                handle = AutoCapture()
                opened.append(handle)
                return handle

        self.service.play_sound = sound
        self.service.capture_factory = AutoNpcap
        self.service.pipeline_factory = PacketPipeline
        self.service.command({'command': 'start', 'auto': True})
        self.assertTrue(seen.wait(1))
        self.assertEqual(len(opened), 1)
        self.assertEqual([x['name'] for x in self.service.roster.snapshot()], ['Contact'])
        self.assertEqual([s for s, _ in self.sounds if s is not None], [ALERT_SOUNDS[1]])
        self.assertIn({'type': 'status', 'status': 'capturing', 'device': 'test-device'}, self.messages)
        self.service.stop()
        self.assertTrue(opened[0].closed)
        self.assertIsNone(self.service.worker)

    def test_stop_cancels_after_join_and_blocks_a_record_during_shutdown(self):
        order = []
        service = self.service
        service.play_sound = lambda sound, flags: order.append(('sound', sound, flags))

        class CompletingWorker:
            def join(worker, timeout):
                self.assertTrue(service._audio_lock.acquire(blocking=False))
                service._audio_lock.release()
                order.append(('join', timeout))
                # Simulate the worker completing one final callback during join.
                self.record_event(self.contact(2))

            def is_alive(worker):
                return False

        service.worker = CompletingWorker()
        self.assertTrue(service.stop())
        self.assertEqual(order, [('join', 3), ('sound', None, 0)])
        self.assertEqual(self.messages[-1]['status'], 'stopped')
        self.assertEqual(service.roster.snapshot(), [])
        self.record_event(self.contact(3))
        self.assertEqual(order, [('join', 3), ('sound', None, 0)])

    def test_initial_zero_then_devices_and_invalid_start(self):
        self.assertEqual(self.messages[0]['players'], [])
        self.service.command({'command': 'interfaces'})
        self.assertEqual(self.messages[-1]['adapters'][0]['id'], 'test-device')
        self.service.command({'command': 'start', 'device': 'not-enumerated'})
        self.assertEqual(self.messages[-1]['code'], 'device_unavailable')
        self.assertEqual(FakeNpcap.opened, [])

    def test_stop_without_packets_releases_handle_and_thread(self):
        self.service.command({'command': 'start', 'device': 'test-device'})
        deadline = time.monotonic() + 1
        while not FakeNpcap.opened and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertTrue(FakeNpcap.opened)
        started = time.monotonic()
        self.service.command({'command': 'stop'})
        self.assertLess(time.monotonic() - started, 0.5)
        self.assertTrue(FakeNpcap.opened[0].closed)
        self.assertIsNone(self.service.worker)
        self.assertEqual(self.messages[-1]['status'], 'stopped')
        snapshots = [item for item in self.messages if item['type'] == 'snapshot']
        self.assertEqual(snapshots[-1]['players'], [])

    def test_quit_and_bad_command_are_explicit(self):
        self.service.command({'command': 'unknown'})
        self.assertEqual(self.messages[-1]['code'], 'invalid_command')
        self.service.command({'command': 'quit'})
        self.assertTrue(self.service.closed)

    def test_npcap_missing_is_not_reported_as_empty_success(self):
        def missing():
            raise OSError('missing dll')
        service = RadarService(
            self.messages.append, missing, EmptyPipeline,
            play_sound=lambda sound, flags: self.sounds.append((sound, flags)),
        )
        service.interfaces()
        self.assertEqual(self.messages[-1]['status'], 'error')
        self.assertEqual(self.messages[-1]['code'], 'npcap_unavailable')

    def test_output_is_bounded_and_preserves_latest_snapshot(self):
        gate = threading.Event()
        entered = threading.Event()

        class BlockedStream(io.StringIO):
            def write(self, text):
                entered.set()
                gate.wait(2)
                return super().write(text)

        stream = BlockedStream()
        pump = OutputPump(stream)
        pump.send({'type': 'status', 'status': 'idle'})
        self.assertTrue(entered.wait(1))
        for revision in range(500):
            pump.send({'type': 'snapshot', 'revision': revision, 'players': []})
        with pump.condition:
            self.assertEqual(len(pump.pending), 1)
            self.assertEqual(pump.pending['snapshot']['revision'], 499)
        pump.send({'type': 'interfaces', 'adapters': []})
        pump.send({'type': 'status', 'status': 'capturing'})
        pump.send({'type': 'sound_settings', 'elyEnabled': False, 'asmoEnabled': True})
        pump.send({'type': 'sound_settings', 'elyEnabled': True, 'asmoEnabled': False})
        with pump.condition:
            self.assertEqual(len(pump.pending), 4)
            self.assertEqual(pump.pending['sound_settings']['elyEnabled'], True)
            self.assertEqual(pump.pending['sound_settings']['asmoEnabled'], False)
        gate.set()
        pump.close()
        self.assertIn('"revision":499', stream.getvalue())
        self.assertIn('"type":"sound_settings","elyEnabled":true,"asmoEnabled":false', stream.getvalue())
        self.assertFalse(pump.thread.is_alive())


if __name__ == '__main__':
    unittest.main()
