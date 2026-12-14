"""Direct effects used by the session history, matching the reviewed combat and action readers.

Only complete records are eligible. No damage totals or other kinds of actions.
"""
from __future__ import annotations

from copy import deepcopy
from typing import Any

from vendor.aion_effects import _Reader, DecodeError, SOURCE, SCHEMA_DATE


NOTES_SOURCE = SOURCE.replace("/PROTOCOL.md", "/PROTOCOL-NOTES.md")
A2KIT_HIT_SOURCE = (
    "https://github.com/nuriland/a2kit/blob/"
    "b1ffe3d6a1248bc26d906983f96896f99d740195/game/parse.go"
)
FORMATS = {
    "04 38": ("direct_effect_records", "community_verified_layout"),
}
SOURCES = {
    'a2kit': 'https://github.com/nuriland/a2kit/blob/b1ffe3d6a1248bc26d906983f96896f99d740195/game/parse.go',
    'a2kit_reader': 'https://github.com/nuriland/a2kit/blob/b1ffe3d6a1248bc26d906983f96896f99d740195/game/reader.go',
    'companion': 'https://github.com/TheLoop705/aion2dps/blob/daafd42077a1e7d340df35db9f9ad99db6aa36b2/src/Aion2Companion.Protocol/PacketDecoder.Damage.cs',
}


def _envelope(op: str, data: bytes) -> dict[str, Any]:
    event_type, confidence = FORMATS[op]
    return {
        "opcode": op, "event_type": event_type, "decode_status": "malformed",
        "fields": {}, "field_offsets": {}, "body_bytes": len(data),
        "body_hex": data.hex(), "bytes_read": 0, "trailing_hex": data.hex(),
        "error": None, "partial_reason": None, "source": SOURCE,
        "schema_date": SCHEMA_DATE, "schema_status": "community_documentation",
        "confidence": confidence,
        "documentation": {"reference": SOURCE, "notes": NOTES_SOURCE},
    }


def _direct_record(r: _Reader, index: int) -> tuple[dict[str, Any], str | None]:
    """One 04 38 record, bounded by its documented seq/zero terminator."""
    prefix = f"records[{index}]."
    name = lambda field: prefix + field
    entry: dict[str, Any] = {
        "body_offset": r.pos,
        "target_entity_id_raw": r.varint(name("target_entity_id_raw")),
        "switch_raw": r.varint(name("switch_raw")),
        "flag_raw": r.varint(name("flag_raw")),
        "actor_entity_id_raw": r.varint(name("actor_entity_id_raw")),
        "skill_id_raw": r.u32(name("skill_id_raw")),
        "cast_uid_raw": r.u8(name("cast_uid_raw")),
        "hit_type_raw": r.varint(name("hit_type_raw")),
    }
    switch = entry["switch_raw"]
    entry["layout_raw"] = switch & 0x0F
    entry["hit_type"] = {2: "normal", 3: "critical"}.get(entry["hit_type_raw"])
    entry["hit_type_prior_research_candidate"] = {1: "miss", 6: "resist"}.get(entry["hit_type_raw"])
    entry.update(
        plotter_raw=None, restored_hp_raw=None, angle_raw=None,
        extra_u32_raw=None, amount_raw=None, additional_hits_raw=None,
        linked_marker_raw=None, linked_effect_id_raw=None,
        damage_amount=None, healing_amount=None,
        amount_semantics=None, record_complete=False,
    )
    if switch & 2:
        entry["plotter_raw"] = r.u8(name("plotter_raw"))
        entry["restored_hp_raw"] = r.varint(name("restored_hp_raw"))
        entry["angle_raw"] = r.u8(name("angle_raw"))
        entry["hit_modifiers"] = [
            label for bit, label in (
                (1, "shield_block"), (2, "parry"), (4, "perfect"),
                (8, "double"), (16, "iron_wall"), (32, "regeneration"),
                (64, "perfect_block"),
            ) if entry["plotter_raw"] & bit
        ]
        entry["unknown_plotter_bits_raw"] = entry["plotter_raw"] & ~0x7F
        entry["angle"] = {1: "back", 2: "front"}.get(entry["angle_raw"])
    if switch & 1:
        entry["extra_u32_raw"] = r.u32(name("extra_u32_raw"))
    entry["effect_id_raw"] = r.u32(name("effect_id_raw"))
    entry["hit_sequence_raw"] = r.u32(name("hit_sequence_raw"))
    entry["scalar_padding_present"] = bool(r.pos < len(r.data) and r.data[r.pos] == 0)
    if entry["scalar_padding_present"]:
        r.constant(0, name("scalar_padding_raw"))
    entry["multiplier_raw"] = r.varint(name("multiplier_raw"))
    entry["multiplier_unit"] = "one_hundredth_percent"
    if entry["layout_raw"] != 0:
        entry["amount_raw"] = r.varint(name("amount_raw"))
        # No documented reliable discriminant here distinguishes a healing value
        # from damage across all layouts. Consumers must not sum all values as DPS.
        entry["amount_semantics"] = "unclassified_direct_value"
    else:
        entry["amount_semantics"] = "no_amount_status_or_effect"
    entry["skill_role"] = (
        "spirit_owner_link_not_damage"
        if 16990000 <= entry["skill_id_raw"] <= 16999999
        or 16770000 <= entry["skill_id_raw"] <= 16779999
        else None
    )
    entry["unknown_switch_bits_raw"] = switch & ~0x67
    if entry["unknown_switch_bits_raw"] or entry["flag_raw"] & ~0x04:
        return entry, "unsupported switch bits or form flags; record suffix left raw"
    if switch & 0x20:
        count = r.varint(name("additional_hit_count"))
        if count > len(r.data) - r.pos:
            raise DecodeError("additional hit count exceeds remaining bytes")
        entry["additional_hits_raw"] = [
            r.varint(name(f"additional_hits_raw[{i}]")) for i in range(count)
        ]
        entry["additional_hits_already_in_amount"] = True
    if switch & 0x40:
        entry["linked_marker_raw"] = r.u8(name("linked_marker_raw"))
        entry["linked_effect_id_raw"] = r.u32(name("linked_effect_id_raw"))
    entry["end_sequence_low_raw"] = r.constant(
        entry["hit_sequence_raw"] & 0xFF, name("end_sequence_low_raw")
    )
    entry["end_zero_raw"] = r.constant(0, name("end_zero_raw"))
    if entry["flag_raw"] & 0x04:
        # a2kit hit(): form bit 2 adds an unsigned scalar after the usual
        # sequence/zero terminator. No semantic name is established for it.
        entry["form_flag4_tail_raw"] = r.varint(name("form_flag4_tail_raw"))
        entry["form_flag4_tail_meaning"] = None
    entry["record_complete"] = True
    entry["body_length"] = r.pos - entry["body_offset"]
    return entry, None


def _base_direct(r: _Reader, fields: dict[str, Any]) -> str | None:
    fields["records"] = []
    if not r.data:
        raise DecodeError("04 38: empty body")
    while r.pos < len(r.data):
        start, saved_offsets = r.pos, r.offsets.copy()
        try:
            entry, reason = _direct_record(r, len(fields["records"]))
        except DecodeError as exc:
            if not fields["records"]:
                raise
            # Never scan or skip bytes to invent another record boundary.
            r.pos, r.offsets = start, saved_offsets
            fields["following_record_error"] = str(exc)
            return "valid records followed by a suffix not matching the documented layout"
        fields["records"].append(entry)
        if reason:
            return reason
    return None


def _metadata(result: dict[str, Any], names: tuple[str, ...]) -> None:
    result.update(
        prior_schema_source=result.get('source'),
        source=SOURCES[names[0]], schema_date='2026-12-08',
        schema_status='community_layout_correlated_with_local_wire_samples',
        confidence='structural_variant_not_complete_semantic_validation',
        extension_sources=[SOURCES[name] for name in names],
    )


def _one_byte_number(r: _Reader, name: str) -> int:
    """The sources disagree between u8 and ULEB; only their overlap is admitted."""
    value = r.u8(name)
    if value >= 128:
        raise DecodeError(name + ': high-bit form has unresolved u8/ULEB width')
    return value


def _layout_two(r: _Reader, index: int) -> tuple[dict[str, Any], str | None]:
    """Companion's locally observed switch02/form00/type01 with no amount."""
    start = r.pos
    name = lambda key: f'records[{index}].{key}'
    entry = {'body_offset': start,
             'target_entity_id_raw': r.varint(name('target_entity_id_raw')),
             'switch_raw': r.varint(name('switch_raw')),
             'flag_raw': r.varint(name('flag_raw')),
             'actor_entity_id_raw': r.varint(name('actor_entity_id_raw')),
             'skill_id_raw': r.u32(name('skill_id_raw')),
             'cast_uid_raw': r.u8(name('cast_uid_raw')),
             'hit_type_raw': r.varint(name('hit_type_raw'))}
    if (entry['switch_raw'], entry['flag_raw'], entry['hit_type_raw']) != (2, 0, 1):
        raise DecodeError('unreviewed no-amount direct-effect variant')
    entry['plotter_raw'] = r.u8(name('plotter_raw'))
    entry['restored_hp_raw'] = r.varint(name('restored_hp_raw'))
    entry['angle_raw'] = r.u8(name('angle_raw'))
    entry['effect_id_raw'] = r.u32(name('effect_id_raw'))
    entry['hit_sequence_raw'] = r.u32(name('hit_sequence_raw'))
    entry['multiplier_raw'] = r.varint(name('multiplier_raw'))
    entry['end_sequence_low_raw'] = r.constant(entry['hit_sequence_raw'] & 255, name('end_sequence_low_raw'))
    entry['end_zero_raw'] = r.constant(0, name('end_zero_raw'))
    entry.update(layout_raw=2, hit_type=None, hit_type_prior_research_candidate='miss',
                 extra_u32_raw=None, amount_raw=None, additional_hits_raw=None,
                 linked_marker_raw=None, linked_effect_id_raw=None, damage_amount=None, healing_amount=None,
                 amount_semantics='no_amount_modifiers_notice', scalar_padding_present=False,
                 multiplier_unit='one_hundredth_percent', unknown_switch_bits_raw=0,
                 unknown_plotter_bits_raw=entry['plotter_raw'] & ~0x7F,
                 angle={1:'back',2:'front'}.get(entry['angle_raw']),
                 skill_role=None, record_complete=True, body_length=r.pos-start)
    entry['hit_modifiers'] = [label for bit,label in ((1,'shield_block'),(2,'parry'),(4,'perfect'),
                           (8,'double'),(16,'iron_wall'),(32,'regeneration'),(64,'perfect_block')) if entry['plotter_raw'] & bit]
    return entry, None


def _array(r: _Reader, name, count_field: str, values_field: str) -> tuple[int, list[int]]:
    count = _one_byte_number(r, name(count_field))
    if count > (len(r.data)-r.pos)//4:
        raise DecodeError(count_field + ': count exceeds remaining u32 entries')
    return count, [r.u32(name(f'{values_field}[{i}]')) for i in range(count)]


def _extended_direct_record(r: _Reader, index: int) -> tuple[dict[str, Any], str | None]:
    start, saved = r.pos, r.offsets.copy()
    try:
        entry, reason = _direct_record(r, index)
    except DecodeError:
        r.pos, r.offsets = start, saved
        return _layout_two(r, index)
    if not reason:
        return entry, None
    sw, flag, layout = entry['switch_raw'], entry['flag_raw'], entry['layout_raw']
    # Low bit08/layout12 and other unknown shapes retain the old prefix.
    if sw & ~0x77 or flag & ~0x15 or layout not in (0, 4, 6):
        return entry, reason
    # Sources disagree whether simultaneous form1 and switch40 carry one block
    # or two; no such combination is admitted without a local disambiguation.
    if flag & 1 and sw & 0x40:
        return entry, 'combined form1/switch40 array ordering is unresolved'
    name = lambda key: f'records[{index}].{key}'
    if sw & 0x10 and layout == 4:
        entry['switch_bit10_value_raw'] = _one_byte_number(r, name('switch_bit10_value_raw'))
    if sw & 0x20:
        count = _one_byte_number(r, name('additional_hit_count'))
        if count > len(r.data)-r.pos:
            raise DecodeError('additional hit count exceeds remaining bytes')
        entry['additional_hits_raw'] = [r.varint(name(f'additional_hits_raw[{i}]')) for i in range(count)]
        entry['additional_hits_already_in_amount'] = True
    if flag & 1:
        count, values = _array(r, name, 'form_flag1_effect_count_raw', 'form_flag1_effect_ids_raw')
        entry.update(form_flag1_effect_count_raw=count, form_flag1_effect_ids_raw=values)
    if sw & 0x40:
        count, values = _array(r, name, 'linked_effect_count_raw', 'linked_effect_ids_raw')
        entry.update(linked_effect_count_raw=count, linked_effect_ids_raw=values,
                     linked_marker_raw=count, linked_effect_id_raw=values[0] if count == 1 else None)
    entry['end_sequence_low_raw'] = r.constant(entry['hit_sequence_raw'] & 255, name('end_sequence_low_raw'))
    entry['end_zero_raw'] = r.constant(0, name('end_zero_raw'))
    if flag & 4:
        entry['form_flag4_tail_raw'] = r.varint(name('form_flag4_tail_raw'))
        entry['form_flag4_tail_meaning'] = None
    if flag & 16 and layout == 4:
        entry['form_flag16_tail_raw'] = _one_byte_number(r, name('form_flag16_tail_raw'))
    entry.update(unknown_switch_bits_raw=sw & ~0x77, record_complete=True, body_length=r.pos-start)
    return entry, None


def _direct(data: bytes, old: dict[str, Any]) -> dict[str, Any]:
    r, records = _Reader(data), []
    reason = error = None
    while r.pos < len(data):
        start, saved = r.pos, r.offsets.copy()
        try:
            entry, reason = _extended_direct_record(r, len(records))
            records.append(entry)
            if reason:
                break
        except DecodeError as exc:
            r.pos, r.offsets = start, saved
            error = str(exc)
            reason = 'validated records followed by an unreviewed suffix; no resynchronisation'
            break
    old_read = old['bytes_read'] if old['decode_status'] in ('decoded', 'partial') else 0
    if not records or r.pos <= old_read:
        result = deepcopy(old)
        if error:
            result['action_variant_error'] = error
        return result
    result = deepcopy(old)
    result.update(fields={'records': records}, field_offsets=r.offsets,
                  decode_status='partial' if reason or r.pos < len(data) else 'decoded',
                  bytes_read=r.pos, trailing_hex=data[r.pos:].hex(), error=None, partial_reason=reason)
    result.pop('partial_fields', None)
    if error:
        result['fields']['following_record_error'] = error
    _metadata(result, ('companion', 'a2kit', 'a2kit_reader'))
    result['usable_for_damage_healing_totals'] = False
    result['semantic_limit'] = 'Raw direct-effect fields only. Layout02/type01 has no amount. New count fields admit only u8/ULEB overlap (<128); effect lists do not prove removal, damage or healing.'
    return result


def decode_additional(opcode: str, body: bytes) -> dict[str, Any] | None:
    if opcode != "04 38":
        return None
    data = bytes(body)
    result = _envelope(opcode, data)
    r, fields = _Reader(data), {}
    try:
        reason = _base_direct(r, fields)
        result["fields"] = fields
        result["decode_status"] = "partial" if reason or r.pos < len(data) else "decoded"
        result["partial_reason"] = reason or ("uninterpreted trailing bytes" if r.pos < len(data) else None)
        result["documentation"]["form_flag4_extension"] = A2KIT_HIT_SOURCE
        result["usable_for_damage_healing_totals"] = False
        result["semantic_limit"] = "amount_raw is not assigned to damage or healing without a validated discriminant"
    except DecodeError as exc:
        result["error"] = str(exc)
        result["partial_fields"] = fields
    result.update(bytes_read=r.pos, trailing_hex=data[r.pos:].hex(), field_offsets=r.offsets)
    return result if result["decode_status"] == "decoded" else _direct(data, result)
