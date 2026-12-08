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
from radar_service import ALERT_FLAGS, ALERT_SOUNDS, OutputPump, RadarService, play_windows_sound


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
        with patch('radar_service.decode_player_record', side_effect=ValueError('malformed')):
            self.service._record('a', '45 36', b'', 0)
        self.assertEqual(self.sounds[-1], (None, 0))
        self.assertFalse(self.service.roster.contains('a', 1))
        self.assertTrue(self.service.roster.contains('b', 2))
        self.assertEqual(self.messages[-1]['code'], 'protocol_error')

    def test_capture_failure_cancels_audio_and_preserves_error_reporting(self):
        class BrokenNpcap(FakeNpcap):
            def open_live(self, device):
                raise OSError('capture unavailable')

        self.service.capture_factory = BrokenNpcap
        self.record_event(self.contact(1))
        self.service._capture('test-device')
        self.assertEqual(self.sounds[-1], (None, 0))
        self.assertEqual(self.service.roster.snapshot(), [])
        self.assertEqual(self.messages[-1]['code'], 'capture_error')

    def test_stop_cancels_after_join_and_blocks_a_record_during_shutdown(self):
        order = []
        service = self.service
        service.play_sound = lambda sound, flags: order.append(('sound', sound, flags))

        class CompletingWorker:
            def join(worker, timeout):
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
        gate.set()
        pump.close()
        self.assertIn('"revision":499', stream.getvalue())
        self.assertFalse(pump.thread.is_alive())


if __name__ == '__main__':
    unittest.main()
