"""Bounded passive IPv4/TCP transport for the radar beta.

Only S2C application bytes on the observed port 13328 are decoded. C2S headers
are used for connection lifetime only. No name/opcode-45 search is performed.
Before emitting anything, a canonical frame chain must contain twelve increasing
00 36 server clocks within three seconds (AVION2 transport research, pinned by
the vendor manifest). An intact initial chain is replayed in full, including its
records before the clocks. This is a classifier, not authentication of a server.
"""
from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
import math
import struct
from typing import Callable

from vendor.inspect_aion_capture import lz4_block, varint

MAX_FRAME = 65536
MAX_BUFFER = 1_048_576
MAX_HISTORY = 65536
MAX_FLOWS = 16
MAX_PENDING = 256
MAX_RECEIPT_RUNS = 8192
MAX_PROBE_STEPS = 8192
GAP_TIMEOUT = 2.0
FRAME_TIMEOUT = 3.0
SYNC_TIMEOUT = 8.0


class StreamError(ValueError):
    code = "stream_error"


class CapacityError(StreamError):
    code = "capacity_exceeded"


class RecordError(StreamError):
    """A framed Aion record is unsupported; invalidate only its TCP flow."""


def _unwrap(raw: int, reference: int) -> int:
    return reference + ((raw - reference + (1 << 31)) % (1 << 32)) - (1 << 31)


def _frame(data: bytes | bytearray, start: int):
    """Return (end, opcode+body), or None for a genuinely incomplete frame."""
    for width in range(1, 6):
        if start + width > len(data):
            return None
        if data[start + width - 1] < 128:
            break
    try:
        length, cursor = varint(data, start)
    except ValueError as exc:
        raise StreamError(str(exc)) from exc
    end = cursor + length - 4
    if end < cursor + 2 or end - start > MAX_FRAME:
        raise StreamError("invalid_frame_length")
    if end > len(data):
        return None
    record = bytes(data[cursor:end])
    if 0xF0 <= record[0] <= 0xFE:
        record = record[1:]
    if len(record) < 2:
        raise StreamError("short_opcode")
    return end, record


def _expand(record: bytes, depth: int = 0, budget: list[int] | None = None):
    if budget is None:
        budget = [4_000_000, 100_000]
    if record[:2] != b"\xff\xff":
        budget[1] -= 1
        if budget[1] < 0:
            raise CapacityError("bundle_record_limit")
        return [(record[:2].hex(" ").upper(), record[2:])]
    if depth >= 4 or len(record) < 6:
        raise StreamError("invalid_bundle_depth_or_header")
    expected = struct.unpack_from("<I", record, 2)[0]
    if not 0 < expected <= 1_000_000:
        raise StreamError("invalid_bundle_size")
    budget[0] -= expected
    if budget[0] < 0:
        raise CapacityError("bundle_expansion_limit")
    try:
        decoded = lz4_block(record[6:], expected)
    except ValueError as exc:
        raise StreamError("invalid_lz4: " + str(exc)) from exc
    result, cursor = [], 0
    while cursor < len(decoded):
        if decoded[cursor] == 0:
            cursor += 1
            continue
        parsed = _frame(decoded, cursor)
        if parsed is None:
            raise StreamError("incomplete_bundle_frame")
        cursor, child = parsed
        result.extend(_expand(child, depth + 1, budget))
    return result


def _tcp(packet: bytes, linktype: int):
    """Return one validated IPv4 TCP header/payload, or None for other traffic."""
    if linktype == 1:
        if len(packet) < 14:
            raise StreamError("truncated_ethernet")
        kind, offset = struct.unpack_from("!H", packet, 12)[0], 14
        for _ in range(2):
            if kind not in (0x8100, 0x88A8):
                break
            if len(packet) < offset + 4:
                raise StreamError("truncated_vlan")
            kind = struct.unpack_from("!H", packet, offset + 2)[0]
            offset += 4
        if kind == 0x86DD:
            raise StreamError("ipv6_not_supported")
        if kind != 0x0800:
            return None
        packet = packet[offset:]
    elif linktype not in (12, 101):
        raise StreamError(f"unsupported_linktype_{linktype}")
    if not packet:
        raise StreamError("empty_ip")
    if packet[0] >> 4 != 4:
        raise StreamError("ip_version_not_supported")
    if len(packet) < 20:
        raise StreamError("truncated_ipv4")
    ihl = (packet[0] & 15) * 4
    total = struct.unpack_from("!H", packet, 2)[0] or len(packet)
    if ihl < 20 or total < ihl or total > len(packet):
        raise StreamError("invalid_ipv4_length")
    packet = packet[:total]  # NIC padding is not part of the TCP payload.
    if packet[9] != 6:
        return None
    if struct.unpack_from("!H", packet, 6)[0] & 0x3FFF:
        raise StreamError("fragmented_ipv4_not_supported")
    if len(packet) < ihl + 20:
        raise StreamError("truncated_tcp")
    source, destination, sequence = struct.unpack_from("!HHI", packet, ihl)
    if source != 13328 and destination != 13328:
        return None
    tcp_length = (packet[ihl + 12] >> 4) * 4
    if tcp_length < 20 or ihl + tcp_length > len(packet):
        raise StreamError("invalid_tcp_header_length")
    source_ip = ".".join(str(x) for x in packet[12:16])
    target_ip = ".".join(str(x) for x in packet[16:20])
    server_side = source == 13328
    key = ((source_ip, source, target_ip, destination, 6) if server_side
           else (target_ip, destination, source_ip, source, 6))
    return key, server_side, sequence, packet[ihl + 13], packet[ihl + tcp_length:]


@dataclass
class _Flow:
    identifier: str
    started: float
    next_seq: int | None = None
    history_start: int = 0
    history: bytearray = field(default_factory=bytearray)
    buffer: bytearray = field(default_factory=bytearray)
    times: deque = field(default_factory=deque)
    pending: list = field(default_factory=list)
    synced: bool = False
    excluded: bool = False
    server_syn: int | None = None
    client_syn: int | None = None
    client_fin: bool = False
    gap_since: float | None = None
    frame_since: float | None = None
    ready_time: float = 0.0
    payload_started: float | None = None


class PacketPipeline:
    def __init__(self, on_record: Callable, on_reset: Callable, on_sync: Callable):
        self.on_record, self.on_reset, self.on_sync = on_record, on_reset, on_sync
        self._flows: dict[tuple, _Flow] = {}
        self._epoch = 0
        self.stats = dict(packets=0, tcp_payloads=0, records=0, bundles=0,
                          synced_flows=0, resets=0, duplicates=0, errors=0,
                          ignored_packets=0, unsynced_bytes_discarded=0,
                          tls_excluded=0, reset_reasons={}, active_flows=0)

    def _new(self, key: tuple, timestamp: float) -> _Flow:
        if len(self._flows) >= MAX_FLOWS:
            raise CapacityError("flow_capacity_exceeded")
        self._epoch += 1
        identifier = f"tcp:{key[0]}:{key[1]}>{key[2]}:{key[3]}#{self._epoch}"
        flow = _Flow(identifier, timestamp)
        self._flows[key] = flow
        self.stats["active_flows"] = len(self._flows)
        return flow

    def _reset(self, key: tuple, reason: str):
        flow = self._flows.pop(key, None)
        if flow is None:
            return
        self.stats["resets"] += 1
        reasons = self.stats["reset_reasons"]
        reasons[reason] = reasons.get(reason, 0) + 1
        self.stats["active_flows"] = len(self._flows)
        self.on_reset(flow.identifier, reason)

    def clear(self, reason: str = "stopped"):
        for key in list(self._flows):
            self._reset(key, reason)

    def reset_flow(self, identifier: str, reason: str):
        """Invalidate a buffered selection replay by exact generation ID."""
        for key, flow in list(self._flows.items()):
            if flow.identifier == identifier:
                self._reset(key, reason)
                return True
        return False

    def tick(self, timestamp: float):
        if not math.isfinite(timestamp):
            raise StreamError("invalid_receive_timestamp")
        for key, flow in list(self._flows.items()):
            reason = None
            if flow.excluded:
                continue
            if flow.gap_since is not None and timestamp - flow.gap_since >= GAP_TIMEOUT:
                reason = "tcp_gap_timeout"
            elif flow.synced and flow.frame_since is not None and timestamp - flow.frame_since >= FRAME_TIMEOUT:
                reason = "partial_frame_timeout"
            elif not flow.synced and flow.payload_started is not None and timestamp - flow.payload_started >= SYNC_TIMEOUT:
                reason = "synchronization_timeout"
            if reason:
                self.stats["errors"] += 1
                self._reset(key, reason)

    def feed(self, packet: bytes, linktype: int, timestamp: float):
        self.tick(timestamp)
        self.stats["packets"] += 1
        parsed = _tcp(packet, linktype)
        if parsed is None:
            self.stats["ignored_packets"] += 1
            return
        key, server_side, raw_seq, flags, payload = parsed
        flow = self._flows.get(key)
        syn, fin, rst = bool(flags & 2), bool(flags & 1), bool(flags & 4)
        if flow is None:
            if not payload and not syn:
                return
            if not server_side and not syn:
                return  # Encrypted C2S bodies never create a candidate stream.
            flow = self._new(key, timestamp)
        if syn:
            attr = "server_syn" if server_side else "client_syn"
            old = getattr(flow, attr)
            if (old is not None and old != raw_seq) or (old is None and flow.synced):
                self._reset(key, "new_connection")
                flow = self._new(key, timestamp)
            setattr(flow, attr, raw_seq)
            if server_side and flow.next_seq is None:
                flow.next_seq = raw_seq + 1
                flow.history_start = flow.next_seq
        if rst:
            self._reset(key, "tcp_reset")
            return
        if payload and server_side and not flow.excluded:
            self.stats["tcp_payloads"] += 1
            if flow.payload_started is None:
                flow.payload_started = timestamp
            seq = (raw_seq + int(syn)) & 0xFFFFFFFF
            if flow.next_seq is None:
                flow.next_seq = seq
                flow.history_start = seq
            sequence = _unwrap(seq, flow.next_seq)
            try:
                self._receive(flow, sequence, bytes(payload), timestamp)
            except StreamError as exc:
                self.stats["errors"] += 1
                self._reset(key, str(exc))
                return
        if fin:
            if server_side:
                # The final S2C payload has already been consumed above.
                self._reset(key, "tcp_fin")
            else:
                # TCP half-close: client FIN ends only C2S. The server may still
                # send application records before its own FIN (observed replay).
                flow.client_fin = True

    def _receive(self, flow: _Flow, sequence: int, data: bytes, timestamp: float):
        if sequence > flow.next_seq:
            for other_seq, other_data, _ in flow.pending:
                left, right = max(sequence, other_seq), min(sequence + len(data), other_seq + len(other_data))
                if left < right and data[left-sequence:right-sequence] != other_data[left-other_seq:right-other_seq]:
                    raise StreamError("conflicting_pending_overlap")
                if other_seq <= sequence and sequence + len(data) <= other_seq + len(other_data):
                    self.stats["duplicates"] += 1
                    return
            flow.pending.append((sequence, data, timestamp))
            flow.pending.sort(key=lambda item: item[0])
            if len(flow.pending) > MAX_PENDING or sum(len(item[1]) for item in flow.pending) + len(flow.buffer) > MAX_BUFFER:
                raise CapacityError("tcp_pending_capacity")
            if flow.gap_since is None:
                flow.gap_since = timestamp
            return
        self._accept(flow, sequence, data, timestamp)
        while flow.pending and flow.pending[0][0] <= flow.next_seq:
            sequence, data, previous_time = flow.pending.pop(0)
            self._accept(flow, sequence, data, max(timestamp, previous_time))
        if not flow.pending:
            flow.gap_since = None
        self._process(flow, timestamp)

    def _accept(self, flow: _Flow, sequence: int, data: bytes, timestamp: float):
        end = sequence + len(data)
        left, right = max(sequence, flow.history_start), min(end, flow.next_seq)
        if left < right and data[left-sequence:right-sequence] != flow.history[left-flow.history_start:right-flow.history_start]:
            raise StreamError("conflicting_tcp_overlap")
        if not flow.synced and sequence < flow.history_start:
            if end < flow.history_start:
                raise StreamError("initial_sequence_gap")
            prefix = data[:flow.history_start-sequence]
            flow.history[:0] = prefix
            flow.buffer[:0] = prefix
            flow.history_start = sequence
            flow.times = deque((length, max(ts, timestamp)) for length, ts in flow.times)
            flow.times.appendleft((len(prefix), timestamp))
        if end <= flow.next_seq:
            self.stats["duplicates"] += 1
        else:
            suffix = data[max(0, flow.next_seq-sequence):]
            flow.buffer.extend(suffix)
            flow.history.extend(suffix)
            flow.next_seq = end
            flow.ready_time = max(flow.ready_time, timestamp)
            if flow.times and flow.times[-1][1] == flow.ready_time:
                previous_length, previous_time = flow.times.pop()
                flow.times.append((previous_length+len(suffix), previous_time))
            else:
                flow.times.append((len(suffix), flow.ready_time))
        if len(flow.buffer) > MAX_BUFFER:
            raise CapacityError("tcp_buffer_capacity")
        if len(flow.times) > MAX_RECEIPT_RUNS:
            raise CapacityError("receipt_metadata_capacity")
        if flow.synced and len(flow.history) > MAX_HISTORY:
            removed = len(flow.history) - MAX_HISTORY
            del flow.history[:removed]
            flow.history_start += removed

    def _timestamp_at(self, flow: _Flow, end: int) -> float:
        for length, timestamp in flow.times:
            end -= length
            if end <= 0:
                return timestamp
        raise StreamError("receipt_metadata_mismatch")

    @staticmethod
    def _consume(flow: _Flow, size: int):
        del flow.buffer[:size]
        while size:
            length, timestamp = flow.times.popleft()
            if length > size:
                flow.times.appendleft((length-size, timestamp))
                break
            size -= length

    @staticmethod
    def _probe(data: bytearray, start: int) -> bool:
        cursor, clocks, steps = start, deque(), 0
        try:
            while cursor < len(data):
                steps += 1
                if steps > MAX_PROBE_STEPS:
                    return False
                if data[cursor] == 0:
                    cursor += 1
                    continue
                parsed = _frame(data, cursor)
                if parsed is None:
                    return False
                cursor, record = parsed
                for opcode, body in _expand(record):
                    if opcode != "00 36" or len(body) != 8:
                        continue
                    clock = int.from_bytes(body, "little")
                    if not 946684800000 <= clock <= 4102444800000:
                        return False
                    if clocks and clock <= clocks[-1]:
                        clocks.clear()
                    clocks.append(clock)
                    while clocks and clock - clocks[0] > 3000:
                        clocks.popleft()
                    if len(clocks) >= 12:
                        return True
        except StreamError:
            return False
        return False

    def _process(self, flow: _Flow, timestamp: float):
        if not flow.synced:
            data = flow.buffer
            if len(data) >= 5 and data[0] in range(0x14, 0x18) and data[1] == 3 and data[2] <= 4 and 0 < int.from_bytes(data[3:5], "big") <= 16640:
                flow.excluded = True
                flow.buffer.clear()
                flow.times.clear()
                flow.history.clear()
                self.stats["tls_excluded"] += 1
                return
            start = None
            # Try the original boundary first: preserves identity/load records
            # preceding the first clock, rather than dropping the whole prefix.
            if self._probe(data, 0):
                start = 0
            else:
                position, candidates = 0, 0
                while candidates < 64:
                    position = data.find(b"\x0e\x00\x36", position)
                    if position < 0:
                        break
                    candidates += 1
                    if self._probe(data, position):
                        start = position
                        break
                    position += 1
            if start is None:
                return
            if start:
                self.stats["unsynced_bytes_discarded"] += start
                self._consume(flow, start)
            flow.synced = True
            self.stats["synced_flows"] += 1
            self.on_sync(flow.identifier)
        cursor = 0
        while cursor < len(flow.buffer):
            if flow.buffer[cursor] == 0:
                cursor += 1
                continue
            parsed = _frame(flow.buffer, cursor)
            if parsed is None:
                break
            end, record = parsed
            expanded = _expand(record)
            received = self._timestamp_at(flow, end)
            if record[:2] == b"\xff\xff":
                self.stats["bundles"] += 1
            for opcode, body in expanded:
                self.on_record(flow.identifier, opcode, body, received)
                self.stats["records"] += 1
            cursor = end
        if cursor:
            self._consume(flow, cursor)
            flow.frame_since = None
        if flow.buffer and flow.frame_since is None:
            flow.frame_since = timestamp
        if not flow.buffer:
            flow.frame_since = None
