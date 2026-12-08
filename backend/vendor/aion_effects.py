"""Conservative, offline S2C field decoders; Python standard library only.

Input bodies exclude the two opcode bytes and outer length. No network, files,
catalogues or character state are consulted by decode_event/decode_fields.
Schemas: community AVION2 documentation dated 2026-11-05, not an official or
universal protocol guarantee. Unknown tails remain available, never resynchronised.
Offsets are relative to body byte zero; field_offsets entries use offset/length.

decode_event always returns an envelope. decode_fields raises DecodeError for
malformed/unsupported records, and otherwise returns the same semantic fields.
"""

from __future__ import annotations

import math
import struct
from typing import Any

SOURCE = (
    "https://github.com/void-cx/avion2/blob/"
    "ade3d8727928daa4d9492a838227a42bc57e50d5/docs/PROTOCOL.md"
)
SCHEMA_DATE = "2026-11-05"
NEVER_END_MS = 4102412400000


class DecodeError(ValueError):
    """A required field or documented constant did not parse strictly."""


class _Reader:
    def __init__(self, data: bytes):
        self.data = data
        self.pos = 0
        self.offsets: dict[str, dict[str, int]] = {}

    def take(self, length: int, name: str) -> bytes:
        start = self.pos
        if length < 0 or start + length > len(self.data):
            raise DecodeError(
                f"{name}: need {length} bytes at {start}, "
                f"only {len(self.data) - start} remain"
            )
        self.pos += length
        self.offsets[name] = {"offset": start, "length": length}
        return self.data[start:self.pos]

    def number(self, fmt: str, name: str) -> int | float:
        value = struct.unpack("<" + fmt, self.take(struct.calcsize("<" + fmt), name))[0]
        if fmt == "f" and not math.isfinite(value):
            raise DecodeError(f"{name}: non-finite float")
        return value

    def u8(self, name: str) -> int:
        return int(self.number("B", name))

    def u16(self, name: str) -> int:
        return int(self.number("H", name))

    def u32(self, name: str) -> int:
        return int(self.number("I", name))

    def u64(self, name: str) -> int:
        return int(self.number("Q", name))

    def i64(self, name: str) -> int:
        return int(self.number("q", name))

    def varint(self, name: str) -> int:
        start, value = self.pos, 0
        for i in range(5):
            if self.pos >= len(self.data):
                raise DecodeError(f"{name}: truncated ULEB128 at {start}")
            byte = self.data[self.pos]
            self.pos += 1
            if i == 4 and byte > 0x0F:
                raise DecodeError(f"{name}: ULEB128 exceeds uint32 at {start}")
            value |= (byte & 0x7F) << (7 * i)
            if not byte & 0x80:
                if i and byte == 0:
                    raise DecodeError(f"{name}: non-minimal ULEB128 at {start}")
                self.offsets[name] = {"offset": start, "length": self.pos - start}
                return value
        raise DecodeError(f"{name}: unterminated ULEB128 at {start}")

    def constant(self, value: int, name: str) -> int:
        actual = self.u8(name)
        if actual != value:
            raise DecodeError(f"{name}: expected {value:#04x}, got {actual:#04x}")
        return actual

    def string8(self, name: str) -> str:
        length = self.u8(name + "_byte_length")
        raw = self.take(length, name)
        try:
            return raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            raise DecodeError(f"{name}: invalid UTF-8") from exc

    def position(self, name: str) -> dict[str, Any]:
        return {
            "x": self.number("f", name + ".x"),
            "y": self.number("f", name + ".y"),
            "z": self.number("f", name + ".z"),
            "unit": "game_world_unit",
            "axes": "x_y_horizontal_z_up",
        }


EVENT_TYPES = {
    "2A 38": "buff_added", "2B 38": "buff_updated", "2C 38": "buff_removed",
    "00 8D": "resource_update", "01 38": "own_skill_response",
    "02 38": "skill_cast", "21 8D": "combat_state",
    "33 36": "own_character_identity_prefix", "45 36": "player_spawn_prefix",
    "56 36": "own_combat_power", "1D 56": "own_item_level",
}


def _buff(r: _Reader, op: str, out: dict[str, Any]) -> None:
    out["recipient_entity_id_raw"] = r.varint("recipient_entity_id_raw")
    if op == "2A 38":
        out["add_marker_raw"] = r.constant(1, "add_marker_raw")
    out["flags_raw"] = r.u8("flags_raw")
    out["buff_instance_id_raw"] = r.varint("buff_instance_id_raw")
    out["abnormal_id_raw"] = r.u32("abnormal_id_raw")
    out["duration_ms_raw"] = r.i64("duration_ms_raw")
    out["end_server_epoch_ms_raw"] = r.i64("end_server_epoch_ms_raw")
    out["caster_entity_id_raw"] = r.varint("caster_entity_id_raw")
    out["level_raw"] = r.u8("level_raw")
    out["skill_id_raw"] = r.u32("skill_id_raw") if out["flags_raw"] & 2 else None
    out["reapplied_raw"] = r.u8("reapplied_raw")
    out["caster_position"] = r.position("caster_position")
    if out["duration_ms_raw"] < -1:
        raise DecodeError("duration_ms_raw: negative duration other than -1")
    out.update(
        duration_ms=None if out["duration_ms_raw"] == -1 else out["duration_ms_raw"],
        duration_is_permanent=out["duration_ms_raw"] == -1,
        expires_at_server_epoch_ms=(
            None if out["end_server_epoch_ms_raw"] == NEVER_END_MS
            else out["end_server_epoch_ms_raw"]
        ),
        end_is_never=out["end_server_epoch_ms_raw"] == NEVER_END_MS,
        is_reapplication=True if out["reapplied_raw"] == 2 else None,
        effect_name=None, effect_category=None, is_potion=None, skill_name=None,
        position_subject="caster_not_recipient",
    )


def _removed(r: _Reader, out: dict[str, Any]) -> None:
    out["recipient_entity_id_raw"] = r.varint("recipient_entity_id_raw")
    out["removal_count"] = r.u8("removal_count")
    out["removals"] = []
    for i in range(out["removal_count"]):
        prefix = f"removals[{i}]."
        entry = {
            "kind_raw": r.u8(prefix + "kind_raw"),
            "buff_instance_id_raw": r.varint(prefix + "buff_instance_id_raw"),
            "reason_raw": r.u8(prefix + "reason_raw"),
            "remover_entity_id_raw": None, "skill_id_raw": None, "effect_id_raw": None,
        }
        if entry["kind_raw"] & 7 == 7:
            entry["remover_entity_id_raw"] = r.varint(prefix + "remover_entity_id_raw")
            entry["skill_id_raw"] = r.u32(prefix + "skill_id_raw")
            entry["effect_id_raw"] = r.u32(prefix + "effect_id_raw")
        entry["reason"] = "expired" if entry["reason_raw"] == 1 else None
        out["removals"].append(entry)


def _identity(r: _Reader, op: str, out: dict[str, Any]) -> str:
    out["entity_id_raw"] = r.varint("entity_id_raw")
    out["mask1_raw"] = r.u32("mask1_raw")
    out["mask2_raw"] = r.u8("mask2_raw")
    out.update(character_name=None, server_id_raw=None, class_code_raw=None,
               level_raw=None, character_id_raw=None, guild_name=None,
               faction_id_raw=None, faction_name=None)
    # No string search: the name here is the character-name field, never a legion.
    if not out["mask2_raw"] & 1:
        return "name flag absent; remaining identity layout not interpreted"
    out["character_name"] = r.string8("character_name")
    if op == "33 36":
        out["server_id_raw"] = r.u16("server_id_raw")
    out["class_code_raw"] = r.u32("class_code_raw")
    if op == "33 36":
        out["unknown_byte_after_class_raw"] = r.u8("unknown_byte_after_class_raw")
        out["level_raw"] = r.u32("level_raw")
    # Spawn position/faction and further identity blocks are deliberately not
    # guessed from nearby bytes. The entire remainder is retained by the wrapper.
    return "documented identity prefix only; later fields remain raw"


def _parse(r: _Reader, op: str, out: dict[str, Any]) -> str | None:
    if op in ("2A 38", "2B 38"):
        _buff(r, op, out)
    elif op == "2C 38":
        _removed(r, out)
    elif op == "00 8D":
        out["entity_id_raw"] = r.varint("entity_id_raw")
        out["kind_raw"] = r.u8("kind_raw")
        out["unknown_byte_raw"] = r.u8("unknown_byte_raw")
        out["resource_id_raw"] = r.u8("resource_id_raw")
        out["current_value_raw"] = r.u32("current_value_raw")
        rid = out["resource_id_raw"]
        out["resource_name"] = {0: "HP", 1: "MP", 6: "flight_time"}.get(rid)
        out["current_value"] = out["current_value_raw"] / 10000 if rid == 6 else out["current_value_raw"]
        out["unit"] = {0: "HP", 1: "MP", 6: "seconds"}.get(rid)
        out["maximum_value"] = None  # The packet does not contain a maximum.
    elif op == "01 38":
        for i in range(3):
            r.constant(0, f"success_prefix[{i}]")
        out["skill_id_raw"] = r.u32("skill_id_raw")
        out.update(subject_scope="own_character", response="documented_success_form",
                   cooldown_started=True, cooldown_duration_ms=None, skill_name=None)
    elif op == "02 38":
        out["actor_entity_id_raw"] = r.varint("actor_entity_id_raw")
        out["reserved_raw"] = r.constant(0, "reserved_raw")
        out["skill_id_raw"] = r.u32("skill_id_raw")
        out["cast_sequence_raw"] = r.u8("cast_sequence_raw")
        out["cast_kind_raw"] = r.u8("cast_kind_raw")
        out["target_entity_id_raw"] = r.varint("target_entity_id_raw")
        out["facing_degrees"] = r.number("f", "facing_degrees")
        out["target_position"] = r.position("target_position") if out["cast_kind_raw"] == 2 else None
        out.update(actor_position=None, skill_name=None, is_potion=None)
    elif op == "21 8D":
        out["entity_id_raw"] = r.varint("entity_id_raw")
        out["reserved_raw"] = r.constant(0, "reserved_raw")
        out["state_raw"] = r.u8("state_raw")
        out["in_combat"] = {0: False, 1: True}.get(out["state_raw"])
    elif op in ("33 36", "45 36"):
        return _identity(r, op, out)
    elif op == "56 36":
        out["combat_power_raw"] = r.u64("combat_power_raw")
        out["highest_combat_power_raw"] = r.u64("highest_combat_power_raw")
        out.update(subject_scope="own_character", entity_id_raw=None, unit="CP")
    elif op == "1D 56":
        out["item_level_raw"] = r.u32("item_level_raw")
        out["highest_item_level_raw"] = r.u32("highest_item_level_raw")
        out.update(subject_scope="own_character", entity_id_raw=None, unit="item_level")
    else:
        raise DecodeError(f"unsupported opcode {op}")
    return None


def decode_event(opcode: str, body: bytes) -> dict[str, Any]:
    """Decode one body; malformed input keeps raw bytes and incomplete fields.

    Only decoded/partial envelopes contain trusted fields. On malformed input,
    tentative fields are under partial_fields and fields is empty. A partial
    result means a valid prefix, not an interpretation of its trailing bytes.
    Optional absent data and unlooked-up names use None, never invented zeroes.
    """
    if not isinstance(body, (bytes, bytearray, memoryview)):
        raise TypeError("body must be bytes-like, excluding the opcode")
    data = bytes(body)
    result: dict[str, Any] = {
        "opcode": opcode, "event_type": None, "decode_status": "malformed",
        "fields": {}, "field_offsets": {}, "body_bytes": len(data),
        "body_hex": data.hex(), "bytes_read": 0, "trailing_hex": data.hex(),
        "error": None, "partial_reason": None, "source": SOURCE,
        "schema_date": SCHEMA_DATE, "schema_status": "community_documentation",
    }
    try:
        raw_op = bytes.fromhex(opcode)
        if len(raw_op) != 2:
            raise ValueError("opcode must contain exactly two bytes")
    except (ValueError, TypeError) as exc:
        result["error"] = str(exc)
        return result
    op = raw_op.hex(" ").upper()
    result["opcode"] = op
    result["event_type"] = EVENT_TYPES.get(op)
    if op not in EVENT_TYPES:
        result["decode_status"] = "unsupported"
        return result
    reader, fields = _Reader(data), {}
    try:
        reason = _parse(reader, op, fields)
        result["fields"] = fields
        result["decode_status"] = "partial" if reason or reader.pos < len(data) else "decoded"
        result["partial_reason"] = reason or ("uninterpreted trailing bytes" if reader.pos < len(data) else None)
    except DecodeError as exc:
        result["error"] = str(exc)
        result["partial_fields"] = fields
    result.update(bytes_read=reader.pos, trailing_hex=data[reader.pos:].hex(),
                  field_offsets=reader.offsets)
    return result


def decode_fields(opcode: str, body: bytes) -> dict[str, Any]:
    """Strict field-only convenience API; use decode_event to preserve metadata."""
    result = decode_event(opcode, body)
    if result["decode_status"] not in ("decoded", "partial"):
        raise DecodeError(result["error"] or f"unsupported opcode {opcode}")
    return result["fields"]


if __name__ == "__main__":
    import argparse
    import collections
    import json

    parser = argparse.ArgumentParser(description="Validate local events.jsonl; no writes or network")
    parser.add_argument("events_jsonl")
    args = parser.parse_args()
    counts: dict[str, Any] = collections.defaultdict(collections.Counter)
    errors = []
    with open(args.events_jsonl, encoding="utf-8") as source_file:
        for line_number, line in enumerate(source_file, 1):
            event = json.loads(line)
            decoded = decode_event(event["opcode"], bytes.fromhex(event["body_hex"]))
            counts[decoded["opcode"]][decoded["decode_status"]] += 1
            if decoded["error"] and len(errors) < 20:
                errors.append({"line": line_number, "opcode": decoded["opcode"], "error": decoded["error"]})
    print(json.dumps({"counts": counts, "first_errors": errors}, indent=2))
