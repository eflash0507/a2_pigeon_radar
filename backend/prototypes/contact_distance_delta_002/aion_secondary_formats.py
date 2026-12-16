"""Offline secondary forms corroborated by public struct order and local bytes.

A2Core's generated usmap ordinals are NOT wire opcode mappings. Its generic
serializer also does not specify these wire varints/presence masks. Only the
observed forms below are admitted, with community-inferred meanings explicit.
No faction, ownership, CP, GS, real-time persistence or buff removal is inferred.
"""

from __future__ import annotations

from typing import Any

try:
    from vendor.aion_effects import DecodeError, _Reader
    from .aion_world_formats import decode_additional as decode_world
except ImportError:
    from aion_effects import DecodeError, _Reader
    from aion_world_formats import decode_additional as decode_world


SOURCE_ROOT = "https://github.com/Addiboii/A2Core/blob/2b5f72c141da5f123fafa9734750bbab57a11929/"
SOURCE = SOURCE_ROOT + "tools/packet_structs.py"
SOURCE_DATE = "2026-10-30"
CHECKED_DATE = "2026-12-08"
FORMATS = {
    "3C 37": ("relocation", "CharWarpLeave_NT", 4879),
    "39 E2": ("elemental_summon_activated", "ElementalSummonActivate_NT", 17119),
    "3A E2": ("elemental_summon_deactivated", "ElementalSummonDeactivate_NT", 17128),
    "2D 38": ("effect_immunity_notice", "ImmuneAbnormal_NT", 5482),
}


def _metadata(op: str) -> dict[str, Any]:
    return {
        "source": SOURCE + "#L" + str(FORMATS[op][2]),
        "schema_date": SOURCE_DATE,
        "schema_checked_on": CHECKED_DATE,
        "schema_status": "community_struct_order_correlated_with_local_wire_samples",
        "schema_confidence": "observed_wire_variant_with_community_inferred_meanings",
        "source_struct_name": FORMATS[op][1],
        "source_region_validation": "one local capture; no universal Global/KR/TW claim",
        "documentation_sources": [SOURCE, SOURCE_ROOT + "tools/protocol_knowledge.py#L1"],
        "schema_warnings": [
            "Struct names/property order corroborate meanings; usmap ordinals are not wire opcodes.",
            "The source generic serializer does not validate these masks or ULEB widths.",
            "No faction, owner binding, CP, GS or presence guarantee is derived.",
        ],
        "field_meanings": {},
    }


def _envelope(op: str, data: bytes) -> dict[str, Any]:
    return {
        "opcode": op, "event_type": FORMATS[op][0], "decode_status": "malformed",
        "fields": {}, "field_offsets": {}, "body_bytes": len(data),
        "body_hex": data.hex(), "bytes_read": 0, "trailing_hex": data.hex(),
        "error": None, "partial_reason": None, **_metadata(op),
    }


def _relocation(data: bytes) -> dict[str, Any]:
    # Keep precisely the existing prefix, entity scope and field offsets. An
    # unsupported/truncated suffix cannot invalidate its separately read XYZ.
    result = decode_world("3C 37", data)
    assert result is not None
    if result["decode_status"] == "malformed":
        return result
    result["extension_documentation"] = _metadata("3C 37")
    if result["fields"]["flags_raw"] != 3:
        result["partial_reason"] = "relocation suffix validated only for flags 03; existing prefix retained"
        return result
    r = _Reader(data)
    r.pos = result["bytes_read"]
    r.offsets = result["field_offsets"].copy()
    extension: dict[str, Any] = {}
    try:
        extension["move_state_raw"] = r.u8("move_state_raw")
        extension["move_substate_raw"] = r.u8("move_substate_raw")
        extension["reason_raw"] = r.u8("reason_raw")
        # These controls distinguish the single observed wire form. A different
        # state/reason may have optional fields and is not extrapolated here.
        if (extension["move_state_raw"], extension["move_substate_raw"], extension["reason_raw"]) != (7, 2, 1):
            raise DecodeError("unvalidated relocation state/substate/reason variant")
        extension["skill_id_raw"] = r.u32("skill_id_raw")
        extension["effect_id_raw"] = r.u32("effect_id_raw")
        extension["duration_raw"] = r.varint("duration_raw")
        if r.pos != len(data):
            raise DecodeError("unexpected trailing bytes in observed relocation form")
    except DecodeError as exc:
        result["partial_reason"] = "relocation suffix not validated; existing prefix retained"
        result["extension_error"] = str(exc)
        return result
    result["prefix_source"] = result["source"]
    result.update(_metadata("3C 37"))
    result["fields"].update(extension, duration_unit=None)
    result["field_meanings"].update(
        position="position of entity_id_raw, never the summoner by inference",
        move_state_raw="community CharWarpLeave move-state enum; numeric value retained",
        move_substate_raw="community CharWarpLeave move-substate enum; numeric value retained",
        reason_raw="community CharWarpLeave reason enum; numeric value retained",
        skill_id_raw="matches the preceding same-actor 02 38 skill in all 21 observed forms",
        effect_id_raw="community effect-id position; not mapped to an effect catalogue",
        duration_raw="community duration property; ULEB32 value; units not calibrated",
    )
    result.update(decode_status="decoded", partial_reason=None, error=None,
                  bytes_read=r.pos, trailing_hex="", field_offsets=r.offsets)
    return result


def _summon(r: _Reader, op: str, fields: dict[str, Any], result: dict[str, Any]) -> str | None:
    fields["mask_raw"] = mask = r.u8("mask_raw")
    allowed = (1, 3) if op == "39 E2" else (1,)
    if mask not in allowed:
        return "unvalidated elemental notice mask; no search for an entity id"
    fields["group_type_raw"] = r.u8("group_type_raw")
    fields["entity_id_raw"] = r.varint("entity_id_raw")
    if not fields["entity_id_raw"]:
        raise DecodeError("elemental notice entity id is zero")
    fields["subject_scope"] = "entity_id_only"
    fields["life_time_ms_raw"] = r.u32("life_time_ms_raw") if mask == 3 else None
    fields["life_time_unit"] = "milliseconds" if mask == 3 else None
    result["field_meanings"].update(
        mask_raw="observed 01: group/entity; 03 activation adds a u32 lifetime; other masks unsupported",
        group_type_raw="community elemental group enum; no element-name mapping inferred",
        entity_id_raw="matches a 41 36 spawn id in all 42 observed activation/deactivation forms",
        life_time_ms_raw="community lifetime property; absent means unknown, not zero/permanent",
    )
    result["schema_warnings"].append(
        "A 30000-ms lifetime was followed by deactivation after about 30.052 s and 6.448 s; do not infer a TTL or continued presence."
    )
    return None


def _immunity(r: _Reader, fields: dict[str, Any], result: dict[str, Any]) -> str | None:
    fields["entity_id_raw"] = r.varint("entity_id_raw")
    if not fields["entity_id_raw"]:
        raise DecodeError("effect immunity notice entity id is zero")
    fields["subject_scope"] = "entity_id_only"
    fields["effect_count_raw"] = count = r.varint("effect_count_raw")
    if count != 1:
        return "only the observed one-effect immunity notice is validated"
    fields["effect_ids_raw"] = [r.u32("effect_ids_raw[0]")]
    fields["meaning_status"] = "community_inferred_effect_immunity_notice"
    result["field_meanings"].update(
        effect_ids_raw="community abnormal-effect-id list; all seven samples immediately follow matching 05 38 effects",
        meaning_status="ImmuneAbnormal_NT struct-name interpretation, not a buff-removal instruction",
    )
    result["schema_warnings"].append("This event must not remove buffs or imply persistent immunity.")
    return None


def decode_additional(opcode: str, body: bytes) -> dict[str, Any] | None:
    """Decode the admitted variants; None means this module does not own it.

    Malformed new records expose tentative values only in partial_fields.
    Unsupported masks/counts expose their strict prefix and leave the tail raw.
    A failed relocation extension always preserves the prior validated prefix.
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
        reason = _immunity(r, fields, result) if op == "2D 38" else _summon(r, op, fields, result)
        if not reason and r.pos != len(data):
            raise DecodeError("unexpected trailing bytes in observed secondary form")
        result.update(fields=fields, decode_status="partial" if reason else "decoded", partial_reason=reason)
    except DecodeError as exc:
        result.update(error=str(exc), partial_fields=fields)
    result.update(bytes_read=r.pos, trailing_hex=data[r.pos:].hex(), field_offsets=r.offsets)
    return result
