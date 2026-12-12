"""Transport regression tests; no live capture is opened by this suite."""
import ctypes
import os
from pathlib import Path
import struct
import sys
import threading
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from packet_stream import PacketPipeline, StreamError, CapacityError, RecordError, _expand, _frame
from npcap_capture import Capture, _Header, _Stats, _Timeval


def leb(value):
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def frame(opcode, body=b""):
    record = bytes.fromhex(opcode) + body
    return leb(len(record) + 4) + record


def clocks(count=12, base=1_796_000_000_000):
    return b"".join(frame("00 36", struct.pack("<Q", base + n * 50)) for n in range(count))


def ipv4(payload=b"", seq=100, flags=0x18, server=True, *, total_zero=False):
    source, target = ((13328, 50000) if server else (50000, 13328))
    tcp = struct.pack("!HHIIBBHHH", source, target, seq & 0xFFFFFFFF, 0, 0x50, flags, 8192, 0, 0)
    addresses = bytes([1, 2, 3, 4, 10, 0, 0, 2]) if server else bytes([10, 0, 0, 2, 1, 2, 3, 4])
    header = struct.pack("!BBHHHBBH", 0x45, 0, 0 if total_zero else 40+len(payload), 1, 0, 64, 6, 0) + addresses
    return header + tcp + payload


def literal_bundle(data):
    length = len(data)
    encoded = bytearray([min(15, length) << 4])
    if length >= 15:
        remaining = length - 15
        while remaining >= 255:
            encoded.append(255)
            remaining -= 255
        encoded.append(remaining)
    encoded.extend(data)
    return frame("FF FF", struct.pack("<I", length) + encoded)


class PacketPipelineTests(unittest.TestCase):
    def setUp(self):
        self.records, self.resets, self.sync = [], [], []
        self.pipeline = PacketPipeline(lambda *args: self.records.append(args),
                                       lambda *args: self.resets.append(args), self.sync.append)

    def feed(self, data, seq=100, timestamp=1.0, flags=0x18, server=True):
        self.pipeline.feed(ipv4(data, seq, flags, server), 101, timestamp)

    def test_should_preserve_spawn_before_clock_confirmation_and_receipt_time(self):
        spawn = frame("45 36", b"earlier-identity")
        self.feed(spawn, timestamp=1)
        self.assertEqual(self.records, [])
        self.feed(clocks(), seq=100+len(spawn), timestamp=2)
        self.assertEqual(self.records[0][1:], ("45 36", b"earlier-identity", 1))
        self.assertEqual(len(self.sync), 1)
        self.assertEqual(len(self.records), 13)

    def test_should_handle_fragmented_varint_and_frame(self):
        data = frame("45 36", b"x" * 180) + clocks()
        for i, value in enumerate(data):
            self.feed(bytes([value]), seq=100+i, timestamp=1+i/1000)
        self.assertEqual(self.records[0][2], b"x"*180)
        self.assertEqual(len(self.records), 13)

    def test_should_restore_out_of_order_bytes_and_use_gap_completion_time(self):
        data = clocks() + frame("45 36", b"position")
        self.feed(b"", seq=99, flags=2)
        self.feed(data[40:], seq=140, timestamp=1.1)
        self.feed(data[:40], seq=100, timestamp=1.2)
        self.assertEqual(len(self.records), 13)
        self.assertTrue(all(row[3] == 1.2 for row in self.records))
        self.assertEqual(self.resets, [])

    def test_should_prepend_initial_reordered_segment_before_synchronization(self):
        data = frame("45 36", b"first") + clocks()
        self.feed(data[40:], seq=140, timestamp=1)
        self.feed(data[:40], seq=100, timestamp=1.1)
        self.assertEqual(self.records[0][1:3], ("45 36", b"first"))

    def test_should_ignore_identical_retransmission_and_detect_conflict(self):
        data = clocks()
        self.feed(data)
        self.feed(data, timestamp=1.1)
        self.assertEqual(len(self.records), 12)
        self.feed(data[:15] + b"X" + data[16:], timestamp=1.2)
        self.assertEqual(self.resets[-1][1], "conflicting_tcp_overlap")
        self.assertEqual(self.pipeline.stats["duplicates"], 1)

    def test_should_handle_sequence_wrap_and_identical_partial_overlap(self):
        data = clocks() + frame("47 36", b"\x05\x07\x00")
        seq = 0xFFFFFFC0
        self.feed(data[:80], seq=seq)
        self.feed(data[60:], seq=(seq+60)&0xFFFFFFFF, timestamp=1.1)
        self.assertEqual(len(self.records), 13)
        self.assertEqual(self.records[-1][1], "47 36")

    def test_should_reset_unfilled_gap_without_expiring_silent_contacts(self):
        self.feed(clocks())
        self.pipeline.tick(100)
        self.assertEqual(self.resets, [])
        self.feed(b"new", seq=100+len(clocks())+5, timestamp=101)
        self.pipeline.tick(103)
        self.assertEqual(self.resets[-1][1], "tcp_gap_timeout")

    def test_should_reset_partial_frame_and_malformed_frame(self):
        self.feed(clocks() + b"\x80")
        self.pipeline.tick(4)
        self.assertEqual(self.resets[-1][1], "partial_frame_timeout")
        self.feed(clocks() + b"\x05\x01", seq=900, timestamp=5)
        self.assertEqual(self.resets[-1][1], "invalid_frame_length")

    def test_should_recover_only_at_verified_clock_chain_after_midstream_prefix(self):
        false_spawn = b"\xff\xff\xff\xff\xff" + frame("45 36", b"untrusted")
        self.feed(false_spawn + clocks() + frame("45 36", b"observed"))
        self.assertEqual(len(self.records), 13)
        self.assertEqual(self.records[-1][2], b"observed")
        self.assertFalse(any(row[2] == b"untrusted" for row in self.records))
        self.assertEqual(self.pipeline.stats["unsynced_bytes_discarded"], len(false_spawn))

    def test_should_reject_nonmonotonic_or_insufficient_clock_evidence(self):
        same = frame("00 36", struct.pack("<Q", 1_796_000_000_000))
        self.feed(same*12)
        self.assertEqual(self.records, [])
        self.pipeline.tick(9)
        self.assertEqual(self.resets[-1][1], "synchronization_timeout")

    def test_should_exclude_tls_and_c2s_application_data(self):
        self.feed(b"\x17\x03\x03\x00\x20" + clocks())
        self.assertEqual(self.pipeline.stats["tls_excluded"], 1)
        self.assertEqual(self.records, [])
        self.pipeline.clear()
        self.feed(clocks(), server=False)
        self.assertEqual(self.records, [])

    def test_should_reset_on_fin_rst_and_reused_connection(self):
        self.feed(clocks())
        old = self.records[0][0]
        self.feed(b"", seq=100+len(clocks()), flags=0x11, timestamp=2)
        self.assertEqual(self.resets[-1], (old, "tcp_fin"))
        self.feed(clocks(), seq=800, timestamp=3)
        self.assertNotEqual(self.records[-1][0], old)
        self.feed(b"", flags=4, timestamp=4)
        self.assertEqual(self.resets[-1][1], "tcp_reset")

    def test_should_keep_final_server_record_after_client_half_close(self):
        data = clocks()
        self.feed(data)
        self.feed(b"", seq=700, flags=0x11, server=False, timestamp=2)
        self.assertEqual(self.resets, [])
        final = frame("00 36", struct.pack("<Q", 1_796_000_000_800))
        self.feed(final, seq=100+len(data), flags=0x11, timestamp=3)
        self.assertEqual(len(self.records), 13)
        self.assertEqual(self.records[-1][3], 3)
        self.assertEqual(self.resets[-1][1], "tcp_fin")

    def test_should_decode_nested_bundle_atomically_and_bound_expansion(self):
        data = clocks() + literal_bundle(literal_bundle(frame("45 36", b"inside")))
        self.feed(data)
        self.assertEqual(self.records[-1][1:3], ("45 36", b"inside"))
        nested = frame("45 36", b"no")
        for _ in range(5):
            nested = literal_bundle(nested)
        with self.assertRaises(StreamError):
            _expand(_frame(nested, 0)[1])
        with self.assertRaises(StreamError):
            _expand(b"\xff\xff" + struct.pack("<I", 1_000_001))
        self.feed(frame("FF FF", struct.pack("<I", 2)+b"\x20x"), seq=100+len(data), timestamp=2)
        self.assertEqual(self.resets[-1][1].split(":")[0], "invalid_lz4")

    def test_should_trim_ethernet_padding_and_accept_raw_offload_length(self):
        packet = ipv4(clocks())
        ethernet = bytes(12)+b"\x08\x00"+packet+b"not-IP-data"
        self.pipeline.feed(ethernet, 1, 1)
        self.assertEqual(len(self.records), 12)
        self.pipeline.clear()
        self.pipeline.feed(ipv4(clocks(), total_zero=True), 12, 2)
        self.assertEqual(len(self.records), 24)

    def test_should_reject_unknown_linktype_and_ipv4_fragments(self):
        with self.assertRaisesRegex(StreamError, "unsupported_linktype"):
            self.pipeline.feed(ipv4(clocks()), 999, 1)
        packet = bytearray(ipv4(clocks()))
        packet[6:8] = b"\x20\x00"
        with self.assertRaisesRegex(StreamError, "fragmented_ipv4"):
            self.pipeline.feed(packet, 101, 2)

    def test_should_reject_noncanonical_lengths_and_oversized_frames(self):
        with self.assertRaises(StreamError):
            _frame(b"\x8e\x00\x00\x36"+bytes(8), 0)
        with self.assertRaises(StreamError):
            _frame(leb(70000)+b"\x45\x36", 0)

    def test_should_reject_conflicting_pending_segments(self):
        self.feed(b"", seq=99, flags=2)
        self.feed(b"abc", seq=110, timestamp=1.1)
        self.feed(b"axc", seq=110, timestamp=1.2)
        self.assertEqual(self.resets[-1][1], "conflicting_pending_overlap")

    def test_should_bound_out_of_order_queue(self):
        self.feed(b"", seq=99, flags=2)
        for i in range(257):
            self.feed(b"x", seq=110+i*2, timestamp=1+i/10000)
        self.assertEqual(self.resets[-1][1], "tcp_pending_capacity")

    def test_should_bound_flow_count(self):
        for port in range(50000, 50016):
            packet = bytearray(ipv4(b"", seq=99, flags=2))
            struct.pack_into("!H", packet, 22, port)
            self.pipeline.feed(packet, 101, 1)
        packet = bytearray(ipv4(b"", seq=99, flags=2))
        struct.pack_into("!H", packet, 22, 50100)
        with self.assertRaises(CapacityError):
            self.pipeline.feed(packet, 101, 1)
        self.assertEqual(self.pipeline.stats["active_flows"], 16)

    def test_should_not_emit_partial_children_of_invalid_bundle(self):
        self.feed(clocks())
        invalid_children = frame("45 36", b"should-not-escape") + b"\x05\x01"
        self.feed(literal_bundle(invalid_children), seq=100+len(clocks()), timestamp=2)
        self.assertEqual(len(self.records), 12)
        self.assertTrue(self.resets)

    def test_should_invalidate_a_reused_five_tuple_with_new_syn(self):
        self.feed(b"", seq=99, flags=2)
        self.feed(clocks())
        self.feed(b"", seq=899, flags=2, timestamp=2)
        self.feed(clocks(), seq=900, timestamp=3)
        self.assertEqual(self.resets[-1][1], "new_connection")
        self.assertNotEqual(self.records[0][0], self.records[-1][0])

    def test_rejected_record_resynchronizes_without_emitting_later_records_of_that_epoch(self):
        original = self.pipeline.on_record

        def reject(flow, opcode, body, timestamp):
            if opcode == '45 36':
                raise RecordError('aion_protocol_error')
            original(flow, opcode, body, timestamp)

        self.pipeline.on_record = reject
        self.feed(clocks() + frame('45 36', b'invalid') + frame('47 36', b'stale'))
        self.assertEqual(len(self.records), 12)
        old = self.records[0][0]
        self.assertEqual(self.resets[-1], (old, 'aion_protocol_error'))
        self.assertEqual(self.pipeline.stats['active_flows'], 0)
        self.feed(clocks(), seq=999, timestamp=2)
        self.assertEqual(len(self.records), 24)
        self.assertNotEqual(self.records[-1][0], old)

    def test_callback_programming_error_is_not_swallowed_as_game_protocol_recovery(self):
        def broken(*_):
            raise RuntimeError('callback failure')
        self.pipeline.on_record = broken
        with self.assertRaisesRegex(RuntimeError, 'callback failure'):
            self.feed(clocks())


class NpcapBoundaryTests(unittest.TestCase):
    def test_should_use_windows_long_width_even_on_64bit_python(self):
        self.assertEqual(ctypes.sizeof(_Timeval), 8)
        self.assertEqual(ctypes.sizeof(_Header), 16)
        self.assertEqual(_Header.caplen.offset, 8)
        self.assertEqual(ctypes.sizeof(_Stats), 24)
        self.assertEqual(_Stats.network_dropped.offset, 20)

    def test_should_cancel_wait_immediately(self):
        stop = threading.Event()
        stop.set()
        self.assertTrue(Capture.wait(stop))

    @unittest.skipUnless(os.environ.get("AION_TEST_PCAP"), "Optional local read-only PCAPNG fixture")
    def test_should_read_local_capture_through_real_npcap_offline_api(self):
        from npcap_capture import Npcap
        path = Path(os.environ["AION_TEST_PCAP"])
        self.assertTrue(path.is_file())
        records, resets = [], []
        pipeline = PacketPipeline(lambda *args: records.append(args), lambda *args: resets.append(args), lambda _: None)
        with Npcap().open_offline(path) as capture:
            for _ in range(1_000_000):
                try:
                    received, packet = capture.next_packet()
                except StopIteration:
                    break
                pipeline.feed(packet, capture.linktype, received)
            else:
                self.fail("Capture exceeded the test's packet bound")
        self.assertGreater(len(records), 12)
        self.assertEqual(pipeline.stats["errors"], 0, resets)


if __name__ == "__main__":
    unittest.main()
