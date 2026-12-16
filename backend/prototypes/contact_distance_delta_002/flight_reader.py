"""Existing flight observation helper, without the audit application."""
import math
import struct

class Reader:
    def __init__(self, body):
        self.b, self.p, self.spans = body, 0, {}

    def raw(self, n, field):
        assert 0 <= n <= len(self.b) - self.p, (field, self.p, n)
        start = self.p
        self.p += n
        self.spans[field] = {"offset": start, "length": n}
        return self.b[start:self.p]

    def num(self, fmt, field):
        value = struct.unpack("<" + fmt, self.raw(struct.calcsize("<" + fmt), field))[0]
        if isinstance(value, float):
            assert math.isfinite(value), field
        return value

    def var(self, field):
        start, value = self.p, 0
        for i in range(5):
            assert self.p < len(self.b), field
            v = self.b[self.p]
            self.p += 1
            if i == 4:
                assert v <= 15, field
            value |= (v & 127) << (7 * i)
            if v < 128:
                assert i == 0 or value >= 1 << (7 * i), field
                self.spans[field] = {"offset": start, "length": self.p - start}
                return value
        raise ValueError(field)

    def string(self, field):
        n = self.num("B", field + ".byte_length")
        return self.raw(n, field).decode("utf-8", errors="strict")

    def vec(self, field):
        return {axis: self.num("f", field + "." + axis) for axis in "xyz"}


def evidence(record):
    return {k: record[k] for k in ("event_index", "frame_number", "tcp_stream", "capture_time_utc")}


def parse_movement(record):
    d = record["decoded"]
    op = d["opcode"]
    r = Reader(bytes.fromhex(d["body_hex"]))
    f = {"entity_id_raw": r.var("entity_id_raw")}
    after_entity = r.p
    flags = f["flags_raw"] = r.num("B", "flags_raw")
    assert f["entity_id_raw"] > 0
    if op in ("28 37", "29 37"):
        assert flags & ~(7 if op == "28 37" else 3) == 0
        expected = 28 + ((flags >> 1) & 1) if op == "28 37" else 28
        assert len(r.b) - after_entity == expected
        if flags & 1:
            f["packed_state_raw"] = r.num("B", "packed_state_raw")
        f["position_raw"] = r.vec("position_raw")
        f["velocity_raw"] = r.vec("velocity_raw")
        f["heading_u16_raw"] = r.num("H", "heading_u16_raw")
        if op == "28 37" and flags & 2:
            f["mode_raw"] = r.num("B", "mode_raw")
        if not flags & 1:
            f["packed_state_raw"] = r.num("B", "packed_state_raw")
    else:
        assert op == "2A 37" and flags & ~31 == 0
        expected = 15 + (flags & 14).bit_count() + bool(flags & 17)
        assert len(r.b) - after_entity == expected
        if flags & 1:
            f["packed_state_raw"] = r.num("B", "packed_state_raw")
        f["delta_raw"] = {axis: r.num("b", "delta_raw." + axis) if flags & bit else None
                          for axis, bit in zip("xyz", (2, 4, 8))}
        f["velocity_raw"] = r.vec("velocity_raw")
        f["heading_u16_raw"] = r.num("H", "heading_u16_raw")
        if flags & 16 and not flags & 1:
            f["packed_state_raw"] = r.num("B", "packed_state_raw")
    assert r.p == len(r.b)
    return {**evidence(record), "opcode": op, "fields": f, "field_offsets": r.spans,
            "body_hex": d["body_hex"], "bytes_read": r.p,
            "status": "source_constrained_research_only_not_projected"}
