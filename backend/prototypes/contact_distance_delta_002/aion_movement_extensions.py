"""Bounded offline movement readers; relative offsets never become positions.

Body offsets exclude opcode/framing. The admitted masks and relocation variants
are checked against pinned public layouts and two local captures. Coordinates
belong to the encoded entity only; no faction or continuous track is inferred.
"""

from __future__ import annotations

from typing import Any

try:
    from vendor.aion_effects import DecodeError, _Reader
    from .aion_secondary_formats import decode_additional as decode_secondary
except ImportError:
    from aion_effects import DecodeError, _Reader
    from aion_secondary_formats import decode_additional as decode_secondary


AVION_ROOT = "https://github.com/void-cx/avion2/blob/ade3d8727928daa4d9492a838227a42bc57e50d5/"
MOVE_SOURCE = AVION_ROOT + "src/Avion2.Protocol/Parsers/MovementParsers.cs"
WORLD_SOURCE = AVION_ROOT + "src/Avion2.Protocol/Parsers/WorldParsers.cs"
DOC_SOURCE = AVION_ROOT + "docs/PROTOCOL.md"
WARP_SOURCE = "https://github.com/Addiboii/A2Core/blob/2b5f72c141da5f123fafa9734750bbab57a11929/tools/packet_structs.py#L4879"
FORWARD_SOURCE = "https://github.com/Addiboii/A2Core/blob/2b5f72c141da5f123fafa9734750bbab57a11929/server/Aion.Protocol/Native/PlayerPackets.cs#L491"
FORMATS = {
    "1B 37": "move_start", "1C 37": "move_snapshot",
    "1D 37": "move_offset", "20 37": "gravity_offset", "3C 37": "relocation",
    "2E 37": "forward_attack_move_start", "2F 37": "forward_attack_move_snapshot",
}
ALLOWED_MASKS = {"1B 37": 0x05, "1C 37": 0x05, "1D 37": 0x2F, "20 37": 0x0B}
FORWARD_FLAGS = {"2E 37": (0x33, 0x73), "2F 37": (0x00, 0x02)}


def _metadata(op: str) -> dict[str, Any]:
    return {
        "source": WARP_SOURCE if op == "3C 37" else FORWARD_SOURCE if op in FORWARD_FLAGS else DOC_SOURCE,
        "schema_checked_on": "2026-12-08",
        "schema_status": "community_layout_cross_checked_with_local_wire_samples",
        "schema_confidence": "observed_wire_variants_with_explicit_semantic_limits",
        "source_region_validation": "two local captures; no universal Global/KR/TW or client-version guarantee",
        "documentation_sources": [DOC_SOURCE, WORLD_SOURCE, MOVE_SOURCE, WARP_SOURCE, FORWARD_SOURCE],
        "schema_warnings": [
            "Receipt time is not the precise time of movement.",
            "Relative offsets and velocity are not absolute positions; no track integration is performed.",
            "Entity scope does not imply player identity, faction, current presence or minimap visibility.",
        ],
        "field_meanings": {},
    }


def _envelope(op: str, data: bytes) -> dict[str, Any]:
    return {
        "opcode": op, "event_type": FORMATS[op], "decode_status": "malformed",
        "fields": {}, "field_offsets": {}, "body_bytes": len(data),
        "body_hex": data.hex(), "bytes_read": 0, "trailing_hex": data.hex(),
        "error": None, "partial_reason": None, **_metadata(op),
    }


def _delta(r: _Reader, flags: int, axis_bits: tuple[int, int, int], fields: dict[str, Any]) -> None:
    fields["delta_axis_present"] = {
        axis: bool(bit == 0 or flags & bit) for axis, bit in zip(("x", "y", "z"), axis_bits)
    }
    fields["position_delta_raw"] = {
        axis: int(r.number("b", "position_delta_raw." + axis)) if fields["delta_axis_present"][axis] else 0
        for axis in ("x", "y", "z")
    }
    fields["position_delta_unit"] = "game_world_unit_community_interpretation"
    fields["coordinate_kind"] = "relative_offset_not_absolute_position"
    fields["delta_subject"] = "entity_id_raw"


def _move(r: _Reader, op: str, fields: dict[str, Any], result: dict[str, Any]) -> str | None:
    fields["entity_id_raw"] = r.varint("entity_id_raw")
    if fields["entity_id_raw"] == 0:
        raise DecodeError("movement entity id is zero")
    fields["subject_scope"] = "entity_id_only"
    fields["flags_raw"] = flags = r.u8("flags_raw")
    if op in FORWARD_FLAGS:
        if flags not in FORWARD_FLAGS[op]:
            return "unvalidated forward-movement flag combination; only entity and flags retained"
        return _forward_move(r, op, flags, fields, result)
    fields["unknown_flag_bits_raw"] = flags & ~ALLOWED_MASKS[op]
    if fields["unknown_flag_bits_raw"]:
        return "unvalidated movement flag bits; only entity and flags retained"

    result["field_meanings"].update(
        flags_raw="presence mask; some admitted bits have unknown meaning but locally unchanged layout",
        move_state_raw="raw state byte; no enum name or hostile/friendly meaning inferred",
        heading_raw="community u16 heading, 65536 units per turn; retained raw",
        secondary_heading_raw="second u16 in source layout; retained raw without a separate semantic claim",
    )
    if op in ("1B 37", "1C 37"):
        if flags & 1:
            fields["move_state_raw"] = r.u8("move_state_raw")
        fields["position"] = r.position("position")
        fields["position_subject"] = "entity_id_raw"
        fields["coordinate_kind"] = "absolute_world_position"
        fields["heading_raw"] = r.u16("heading_raw")
        fields["secondary_heading_raw"] = r.u16("secondary_heading_raw")
        if not flags & 1:
            fields["move_state_raw"] = r.u8("move_state_raw")
        result["field_meanings"]["position"] = "absolute position of the encoded entity; world-unit scale is community research"
    elif op == "1D 37":
        if flags & 1:
            fields["move_state_raw"] = r.u8("move_state_raw")
        _delta(r, flags, (2, 4, 8), fields)
        fields["heading_raw"] = r.u16("heading_raw")
        fields["secondary_heading_raw"] = r.u16("secondary_heading_raw")
        if not flags & 1:
            fields["move_state_raw"] = r.u8("move_state_raw")
    else:  # 20 37: dz always present; optional dx,dy and final flag-controlled byte.
        _delta(r, flags, (1, 2, 0), fields)
        fields["heading_raw"] = r.u16("heading_raw")
        fields["velocity_raw"] = {
            axis: r.number("f", "velocity_raw." + axis) for axis in ("x", "y", "z")
        }
        fields["velocity_unit"] = "game_world_unit_per_second_community_interpretation"
        fields["optional_tail_raw"] = r.u8("optional_tail_raw") if flags & 8 else None
        result["field_meanings"]["velocity_raw"] = "three f32 velocity components per source; never an absolute position"
    if op in ("1D 37", "20 37"):
        result["field_meanings"]["position_delta_raw"] = (
            "signed int8 components relative to prior movement; absent components are source-defined zero and have no byte span"
        )
        result["field_meanings"]["delta_axis_present"] = "distinguishes an encoded zero from an absent zero component"
    return None


def _forward_move(r: _Reader, op: str, flags: int, fields: dict[str, Any], result: dict[str, Any]) -> None:
    if op == "2E 37":
        fields["skill_id_raw"] = int(r.number("i", "skill_id_raw"))
        fields["move_state_raw"] = r.u8("move_state_raw")
    fields["position"] = r.position("position")
    fields["position_subject"] = "entity_id_raw"
    fields["coordinate_kind"] = "absolute_world_position"
    fields["movement_vector_raw"] = {
        axis: r.number("f", "movement_vector_raw." + axis) for axis in ("x", "y", "z")
    }
    fields["rotation_raw"] = r.number("f", "rotation_raw")
    if op == "2E 37":
        fields["target_key_i32_raw"] = int(r.number("i", "target_key_i32_raw"))
        fields["target_offset_vector_raw"] = {
            axis: r.number("f", "target_offset_vector_raw." + axis) for axis in ("x", "y", "z")
        }
    control_bit = 0x40 if op == "2E 37" else 0x02
    fields["optional_control_byte_raw"] = (
        r.constant(1, "optional_control_byte_raw") if flags & control_bit else None
    )
    result["field_meanings"].update(
        position="absolute position of the encoded entity in the source layout; no other vector is a position",
        movement_vector_raw="native source calls this direction; generated struct calls it move_velocity_3d; raw components with no calibrated meaning/unit",
        rotation_raw="native source writes f32 in heading-like units; numeric value retained without angle conversion",
        target_key_i32_raw="signed i32 field in source writer, not ULEB; no target identity or ownership binding inferred",
        target_offset_vector_raw="native source calls this a target-relative offset; not an absolute target position",
        optional_control_byte_raw="observed 01 byte, community dead-reckoning boolean interpretation not projected",
        move_state_raw="raw state byte; no enum name inferred",
    )
    result["schema_warnings"].append(
        "Only exact observed forward-movement masks are admitted; local-coordinate and move-end variants remain unsupported."
    )


def _relocation(data: bytes) -> dict[str, Any]:
    # Delegate every already admitted variant unchanged. Unsupported new tails
    # keep the exact trusted prefix, bytes_read and spans from the existing reader.
    result = decode_secondary("3C 37", data)
    assert result is not None
    if result["decode_status"] != "partial" or result["fields"].get("flags_raw") != 3:
        return result
    r = _Reader(data)
    r.pos = result["bytes_read"]
    r.offsets = result["field_offsets"].copy()
    fields: dict[str, Any] = {}
    try:
        fields["move_state_raw"] = r.u8("move_state_raw")
        fields["move_substate_raw"] = r.u8("move_substate_raw")
        fields["reason_raw"] = r.u8("reason_raw")
        if (fields["move_state_raw"], fields["move_substate_raw"], fields["reason_raw"]) != (0, 0, 1):
            return result
        fields["skill_id_raw"] = r.u32("skill_id_raw")
        fields["effect_id_raw"] = r.u32("effect_id_raw")
        fields["duration_raw"] = r.varint("duration_raw")
        if r.pos != len(data):
            raise DecodeError("unexpected trailing bytes in relocation 0/0/1 variant")
    except DecodeError as exc:
        result["movement_extension_error"] = str(exc)
        return result
    result["movement_extension_documentation"] = _metadata("3C 37")
    result["fields"].update(fields, duration_unit=None)
    result["field_meanings"].update(
        move_state_raw="community CharWarpLeave state enum; raw numeric value retained",
        move_substate_raw="community CharWarpLeave substate enum; raw numeric value retained",
        reason_raw="community CharWarpLeave reason enum; raw numeric value retained",
        skill_id_raw="u32 field in community struct order; kept exact without level rounding",
        effect_id_raw="u32 field in community struct order; no catalogue mapping inferred",
        duration_raw="unsigned ULEB32 in locally validated variant; unit uncalibrated",
    )
    result.pop("extension_error", None)
    result.update(decode_status="decoded", partial_reason=None, error=None,
                  bytes_read=r.pos, trailing_hex="", field_offsets=r.offsets)
    return result


def decode_additional(opcode: str, body: bytes) -> dict[str, Any] | None:
    """Return a body-relative envelope or None for an unowned opcode.

    Unknown masks retain only a bounded entity/flags prefix. Truncated new
    movement layouts expose no trusted fields. Relocations preserve the existing
    trusted position prefix whenever a new suffix cannot be validated.
    """
    try:
        wire = bytes.fromhex(opcode)
    except (TypeError, ValueError):
        return None
    op = wire.hex(" ").upper()
    if len(wire) != 2 or op not in FORMATS:
        return None
    if not isinstance(body, (bytes, bytearray, memoryview)):
        raise TypeError("body must be bytes-like, excluding the opcode")
    data = bytes(body)
    if op == "3C 37":
        return _relocation(data)
    result = _envelope(op, data)
    r, fields = _Reader(data), {}
    try:
        reason = _move(r, op, fields, result)
        if not reason and r.pos != len(data):
            reason = "unexpected trailing bytes after validated movement layout; suffix retained raw"
        result.update(fields=fields, decode_status="partial" if reason else "decoded", partial_reason=reason)
    except DecodeError as exc:
        result.update(error=str(exc), partial_fields=fields)
    result.update(bytes_read=r.pos, trailing_hex=data[r.pos:].hex(), field_offsets=r.offsets)
    return result
