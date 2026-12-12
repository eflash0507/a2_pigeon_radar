"""Selection uses fake handles and the real bounded transport; no live capture."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from interface_selection import SelectionError, select_interface
from npcap_capture import CaptureError
from packet_stream import RecordError
from backend.tests.test_packet_stream import clocks, frame, ipv4


class Clock:
    now = 0.0

    def __call__(self):
        return self.now


class Stop:
    def __init__(self, clock, cancel_on_wait=False):
        self.clock = clock
        self.cancelled = False
        self.cancel_on_wait = cancel_on_wait

    def is_set(self):
        return self.cancelled

    def wait(self, duration):
        self.clock.now += duration
        if self.cancel_on_wait:
            self.cancelled = True
        return self.cancelled


class Capture:
    linktype = 101

    def __init__(self, packets, api):
        self.packets = list(packets)
        self.closed = False
        self.closes = 0
        self.api = api
        self.drops = 0
        self.stats_calls = 0

    def next_packet(self):
        if self.closed:
            raise AssertionError('read after close')
        return self.packets.pop(0) if self.packets else None

    def stats(self):
        self.stats_calls += 1
        return {'dropped': self.drops, 'interface_dropped': 0}

    def close(self):
        self.closes += 1
        if not self.closed:
            self.closed = True
            self.api.active -= 1


class Api:
    def __init__(self, scripts):
        self.scripts = scripts
        self.opened = []
        self.active = 0
        self.peak = 0

    def open_live(self, device):
        script = self.scripts[device]
        if isinstance(script, Exception):
            raise script
        capture = Capture(script, self)
        self.opened.append((device, capture))
        self.active += 1
        self.peak = max(self.peak, self.active)
        return capture


class SelectionTests(unittest.TestCase):
    def select(self, api, stop=None):
        clock = Clock()
        stop = stop or Stop(clock)
        return select_interface(
            api, [{'id': key, 'name': 'Same display name'} for key in api.scripts],
            stop, clock=stop.clock, receive_clock=lambda: 1.0,
        )

    def test_selects_synchronized_vpn_not_first_name_or_port_and_keeps_prefix(self):
        prefix = frame('45 36', b'appearance-before-clocks')
        payload = prefix + clocks()
        api = Api({'physical': [(1, ipv4(b'unrecognized'))],
                   'vpn': [(1, ipv4(payload))], 'other': []})
        winner = self.select(api)
        self.assertEqual(winner.device, 'vpn')
        self.assertEqual(api.active, 1)
        self.assertFalse(winner.capture.closed)
        self.assertEqual([x.closes for name, x in api.opened if name != 'vpn'], [1, 1])
        records, sync, resets = [], [], []
        winner.activate(on_record=lambda *x: records.append(x),
                        on_sync=sync.append, on_reset=lambda *x: resets.append(x),
                        stop_event=Stop(Clock()))
        self.assertEqual(records[0][1:], ('45 36', b'appearance-before-clocks', 1))
        self.assertEqual(len(records), 13)
        self.assertEqual(len(sync), 1)
        self.assertEqual(winner.events, [])
        winner.pipeline.feed(ipv4(frame('47 36', b'\x05\x01\x00'), seq=100 + len(payload)), 101, 2)
        self.assertEqual(len(records), 14)
        self.assertEqual(records[-1][1], '47 36')
        with self.assertRaises(RuntimeError):
            winner.activate(on_record=lambda *_: None, on_sync=lambda _: None,
                            on_reset=lambda *_: None, stop_event=Stop(Clock()))
        winner.capture.close()
        self.assertEqual(api.active, 0)

    def test_no_later_batch_is_opened_after_a_unique_valid_candidate(self):
        api = Api({f'nic{i}': [(1, ipv4(clocks()))] if i == 2 else [] for i in range(10)})
        winner = self.select(api)
        self.assertEqual(winner.device, 'nic2')
        self.assertEqual(len(api.opened), 4)
        self.assertEqual(api.peak, 4)
        winner.capture.close()

    def test_two_confirmed_candidates_in_one_batch_require_manual_choice(self):
        api = Api({'a': [(1, ipv4(clocks()))], 'b': [(1, ipv4(clocks()))]})
        with self.assertRaisesRegex(SelectionError, 'auto_ambiguous'):
            self.select(api)
        self.assertEqual(api.active, 0)
        self.assertTrue(all(c.closes == 1 for _, c in api.opened))

    def test_no_traffic_is_bounded_in_handles_candidates_time_and_stats(self):
        clock = Clock()
        stop = Stop(clock)
        api = Api({f'nic{i}': [] for i in range(30)})
        with self.assertRaisesRegex(SelectionError, 'auto_no_match'):
            self.select(api, stop)
        self.assertLessEqual(api.peak, 4)
        self.assertEqual(len(api.opened), 16)
        self.assertLessEqual(clock.now, 32.051)
        self.assertTrue(all(c.closes == 1 for _, c in api.opened))
        self.assertTrue(all(c.stats_calls <= 2 for _, c in api.opened))
        self.assertEqual(api.active, 0)

    def test_stop_cancels_wait_without_opening_later_batches(self):
        api = Api({f'nic{i}': [] for i in range(12)})
        stop = Stop(Clock(), cancel_on_wait=True)
        self.assertIsNone(self.select(api, stop))
        self.assertLessEqual(stop.clock.now, 0.05)
        self.assertEqual(len(api.opened), 4)
        self.assertEqual(api.active, 0)

    def test_already_cancelled_request_opens_nothing(self):
        api = Api({'a': []})
        stop = Stop(Clock())
        stop.cancelled = True
        self.assertIsNone(self.select(api, stop))
        self.assertEqual(api.opened, [])

    def test_one_unavailable_interface_does_not_hide_a_working_one(self):
        api = Api({'down': CaptureError('unavailable', 'device_unavailable'),
                   'working': [(1, ipv4(clocks()))]})
        winner = self.select(api)
        self.assertEqual(winner.device, 'working')
        winner.capture.close()

    def test_permissions_are_distinct_from_no_traffic(self):
        api = Api({'a': CaptureError('denied', 'capture_permission')})
        with self.assertRaises(CaptureError) as error:
            self.select(api)
        self.assertEqual(error.exception.code, 'capture_permission')
        self.assertEqual(api.active, 0)

    def test_partial_clock_evidence_does_not_select_an_interface(self):
        api = Api({'a': [(1, ipv4(clocks(count=11)))]})
        with self.assertRaisesRegex(SelectionError, 'auto_no_match'):
            self.select(api)
        self.assertEqual(api.active, 0)

    def test_buffer_limit_discards_candidate_without_partial_replay(self):
        api = Api({'a': [(1, ipv4(clocks()))]})
        with patch('interface_selection.MAX_EVENTS', 5):
            with self.assertRaisesRegex(SelectionError, 'auto_no_match'):
                self.select(api)
        self.assertEqual(api.active, 0)

    def test_cancellation_before_activation_never_delivers_records(self):
        api = Api({'a': [(1, ipv4(clocks()))]})
        winner = self.select(api)
        stop = Stop(Clock())
        stop.cancelled = True
        records = []
        winner.activate(on_record=lambda *x: records.append(x), on_sync=records.append,
                        on_reset=lambda *x: records.append(x), stop_event=stop)
        self.assertEqual(records, [])
        self.assertEqual(winner.events, [])
        winner.capture.close()

    def test_rejected_buffered_record_invalidates_only_its_generation(self):
        payload = frame('45 36', b'invalid') + clocks()
        api = Api({'a': [(1, ipv4(payload))]})
        winner = self.select(api)
        records, resets = [], []

        def record(*args):
            records.append(args)
            raise RecordError('aion_protocol_error')

        winner.activate(on_record=record, on_reset=lambda *x: resets.append(x),
                        on_sync=lambda _: None, stop_event=Stop(Clock()))
        self.assertEqual(len(records), 1)
        self.assertEqual(len(resets), 1)
        self.assertEqual(winner.pipeline.stats['active_flows'], 0)
        fresh = []
        winner.pipeline.on_record = lambda *x: fresh.append(x)
        winner.pipeline.feed(ipv4(clocks(), seq=999), 101, 2)
        self.assertEqual(len(fresh), 12)
        self.assertNotEqual(fresh[0][0], records[0][0])
        winner.capture.close()


if __name__ == '__main__':
    unittest.main()
