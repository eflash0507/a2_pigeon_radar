"""Conservative offline world/movement additions to aion_effects.

Bodies exclude the opcode and frame length. All offsets are body-relative.
Public AVION2 and pinned a2kit layouts are community research, not a guarantee
about this capture or every client. Incomplete layouts remain partial, with
their raw suffixes retained. Spawn prefixes are read sequentially, not scanned.
No entity is presumed to be the local player; summon ownership is not inferred.
"""

from __future__ import annotations

from typing import Any

try:
    from vendor.aion_effects import DecodeError, SCHEMA_DATE, SOURCE, _Reader
except ImportError:  # Direct execution/import with outils on sys.path.
    from aion_effects import DecodeError, SCHEMA_DATE, SOURCE, _Reader


A2KIT_ROOT = "https://github.com/nuriland/a2kit/blob/b1ffe3d6a1248bc26d906983f96896f99d740195/"
A2KIT_PARSE_SOURCE = A2KIT_ROOT + "game/parse.go"
A2KIT_READER_SOURCE = A2KIT_ROOT + "game/reader.go"
A2KIT_WORLD_SOURCE = A2KIT_ROOT + "game/world.go"
A2CORE_ROOT = "https://github.com/Addiboii/A2Core/blob/2b5f72c141da5f123fafa9734750bbab57a11929/"
A2CORE_PLAYER_SOURCE = A2CORE_ROOT + "server/Aion.Protocol/Native/PlayerPackets.cs"
A2CORE_NPC_SOURCE = A2CORE_ROOT + "server/Aion.Protocol/Native/GamePackets.cs"
A2CORE_BOOL_SOURCE = A2CORE_ROOT + "server/Aion.Protocol/Native/PacketWriter.cs"
HELPER_TAIL_SOURCE = "https://github.com/Carchutin19/Aion-2-Helper/blob/c676d286f2417c2dc721df4fec0768f8a772767f/src/EnemyDetails.cs"


EVENT_TYPES = {
    "00 36": "server_clock",
    "03 36": "server_time_sync",
    "41 36": "npc_spawn",
    "42 36": "npc_despawn",
    "4A 36": "entity_stat_values",
    "1C 56": "nearby_item_level",
    "1A 37": "move_stop",
    "1E 37": "gravity_start",
    "3C 37": "relocation",
    "3E 37": "position_fix",
    "3F 37": "position_fix",
    "40 37": "position_fix",
    "46 37": "entity_height",
}

# 33/45 36 prefixes, 56 36 CP and 1D 56 item level are already owned by
# aion_effects. 45 36's position/faction offsets conflict within the reference;
# neither is guessed here. No 50 36 profile occurred in the current capture.


def _entity(r: _Reader, out: dict[str, Any]) -> None:
    out["entity_id_raw"] = r.varint("entity_id_raw")
    out["subject_scope"] = "entity_id_only"


class _SpawnBits:
    """Bools share one byte across status records and outer spawn fields."""

    def __init__(self, reader: _Reader):
        self.reader = reader
        self.offset = 0
        self.index = 8
        self.value = 0

    def read(self, name: str) -> bool:
        if self.index == 8:
            self.offset = self.reader.pos
            self.value = self.reader.u8(name)
            self.index = 0
        self.reader.offsets[name] = {
            "offset": self.offset, "length": 1, "bit_index": self.index,
        }
        value = bool(self.value & (1 << self.index))
        self.index += 1
        return value


def _spawn_tail(r: _Reader, out: dict[str, Any], meta: dict[str, Any]) -> str | None:
    mask = out["spawn_mask_raw"]
    # Other optional structures have source names but no locally checked wire
    # reader. Refuse them before consuming a guessed suffix.
    if mask & ~0x305F:
        return "unsupported spawn outer mask; suffix retained after HP"
    state = out["position_flags_raw"] | (out["position_tag_raw"] << 8)
    if state & ~0x0248:
        return "unsupported common-state mask; suffix retained after HP"
    out["state_mask_raw"] = state
    r.offsets["state_mask_raw"] = {
        "offset": r.offsets["position_flags_raw"]["offset"], "length": 2,
    }
    out["resources"] = {
        label: int(r.number("i", "resources." + label)) for label in (
            "mp", "mp_max", "ap", "ap_max", "sp", "sp_max", "dp", "dp_max",
            "dp_step", "op", "op_max", "fp", "fp_max",
        )
    }
    out["resources_subject"] = "entity_id_raw"
    if state & 0x40:
        out["combat_state_raw"] = r.u8("combat_state_raw")
    if state & 0x200:
        out["relationship_entity_raw"] = r.u8("relationship_entity_raw")
    count = r.varint("abnormal_count_raw")
    if count > 128:
        raise DecodeError("spawn abnormal count exceeds supported bound")
    out["abnormal_count_raw"] = count
    out["abnormals"] = []
    packed = _SpawnBits(r)
    for i in range(count):
        prefix = f"abnormals[{i}]."
        entry: dict[str, Any] = {"flags_raw": r.u8(prefix + "flags_raw")}
        out["abnormals"].append(entry)
        # A2Core labels flags2/4/8 placements as candidates. Current spawn
        # samples only validate source/range bits; do not promote the others.
        if entry["flags_raw"] & ~0x11:
            return "unsupported abnormal optional flags; following spawn fields remain raw"
        entry.update(
            instance_id_raw=r.varint(prefix + "instance_id_raw"),
            effect_id_raw=r.u32(prefix + "effect_id_raw"),
            duration_ms_raw=r.i64(prefix + "duration_ms_raw"),
            expires_at_ms_raw=r.i64(prefix + "expires_at_ms_raw"),
        )
        entry["caster_entity_id_raw"] = (
            r.varint(prefix + "caster_entity_id_raw") if entry["flags_raw"] & 1 else None
        )
        entry["level_raw"] = r.u8(prefix + "level_raw")
        entry["ready_to_remove_raw"] = packed.read(prefix + "ready_to_remove_raw")
        entry["range_base"] = (
            r.position(prefix + "range_base") if entry["flags_raw"] & 16 else None
        )
        entry["range_base_subject"] = "abnormal_range_base_not_automatic_entity_position"
    for bit, field in ((1, "move_state_raw"), (2, "move_substate_raw"), (4, "appear_reason_raw")):
        if mask & bit:
            out[field] = r.u8(field)
    if mask & 8:
        out["aggressive_raw"] = packed.read("aggressive_raw")
    if mask & 16:
        out["parent_entity_id_raw"] = int(r.number("i", "parent_entity_id_raw"))
    if mask & 64:
        return "parent guild descriptor present; its wire layout remains unvalidated"
    stat_count = r.varint("spawn_stat_count_raw")
    if stat_count > 128 or stat_count > max(0, (len(r.data) - r.pos - 4) // 6):
        raise DecodeError("spawn stat count exceeds supported remaining fields")
    out["spawn_stat_count_raw"] = stat_count
    out["spawn_stats"] = [
        {"stat_id_raw": r.u16(f"spawn_stats[{i}].stat_id_raw"),
         "value_i32_raw": int(r.number("i", f"spawn_stats[{i}].value_i32_raw"))}
        for i in range(stat_count)
    ]
    out["character_level_raw"] = r.u32("character_level_raw")
    if not 1 <= out["character_level_raw"] <= 200:
        raise DecodeError("spawn character level outside reviewed community bounds")
    if mask & 0x1000:
        out["spawn_act_id_raw"] = int(r.number("i", "spawn_act_id_raw"))
    if mask & 0x2000:
        out["spawn_unique_key_raw"] = r.u32("spawn_unique_key_raw")
    tag_count = r.varint("tag_count_raw")
    if tag_count > 128 or tag_count > (len(r.data) - r.pos) // 4:
        raise DecodeError("spawn tag count exceeds supported remaining fields")
    out["tag_count_raw"] = tag_count
    out["tags_raw"] = [r.u32(f"tags_raw[{i}]") for i in range(tag_count)]
    return None


def _spawn(r: _Reader, out: dict[str, Any], meta: dict[str, Any]) -> str | None:
    _entity(r, out)
    out["spawn_mask_raw"] = r.u16("spawn_mask_raw")
    # Compatibility alias of the mask's low byte. It is not read again and has
    # no independent span: the public source describes a mask, not a type byte
    # followed by an invariant 20 00 prefix.
    out["kind_raw"] = out["spawn_mask_raw"] & 0xFF
    out["entity_kind"] = {
        0x04: "monster", 0x05: "monster", 0x0C: "npc", 0x0D: "npc",
        0x1C: "effect", 0x1D: "spirit_or_ground_spell",
        0x1F: "spirit_or_ground_spell", 0x5D: "spirit_or_ground_spell",
        0x14: "boss_helper", 0x5F: "summon_or_pet",
    }.get(out["kind_raw"])
    out.update(owner_entity_id_raw=None, faction_id_raw=None, faction_name=None,
               guild_name=None, owner_name_raw=None, hp_raw=None, maximum_hp_raw=None)
    meta["schema_confidence"] = "community_sequential_spawn_prefix_checked_on_local_capture"
    meta["field_meanings"].update(
        kind_raw="derived low byte of spawn_mask_raw; not an independent semantic wire field",
        entity_kind="retained community interpretation of the mask's low byte",
        owner_entity_id_raw="not decoded; spawn kind does not identify an owner",
        owner_name_raw="a2kit labels this optional str8 as owner name; not a guild or an entity-id binding",
        position="position of entity_id_raw, never implicitly its summoner",
        hp_raw="community-labelled current HP of entity_id_raw at this spawn",
        maximum_hp_raw="community-labelled maximum HP of entity_id_raw at this spawn",
        optional_vector_raw="three optional f32 values; physical meaning and units unknown",
    )
    out["description_flag_raw"] = r.varint("description_flag_raw")
    if out["description_flag_raw"] not in (0, 1):
        return "unsupported spawn description flag; no search for a later position marker"
    if out["description_flag_raw"] == 1:
        out["owner_name_raw"] = r.string8("owner_name_raw")
    out["npc_code_raw"] = r.u32("npc_code_raw")
    out["position_flags_raw"] = flags = r.u8("position_flags_raw")
    out["position_tag_raw"] = r.constant(2, "position_tag_raw")
    out["position"] = r.position("position")
    out["position_subject"] = "entity_id_raw"
    out["heading_f32_raw"] = r.number("f", "heading_f32_raw")
    out["heading_u16_raw"] = r.u16("heading_u16_raw")
    out["optional_vector_raw"] = None
    if flags & 8:
        out["optional_vector_raw"] = {
            axis: r.number("f", "optional_vector_raw." + axis) for axis in ("x", "y", "z")
        }
    out["alive_raw"] = r.u8("alive_raw")
    out["hp_raw"] = r.varint("hp_raw")
    out["maximum_hp_raw"] = r.varint("maximum_hp_raw")
    if out["alive_raw"] not in (0, 1) or (out["alive_raw"] == 0 and out["hp_raw"] != 0):
        raise DecodeError("spawn alive/HP fields do not match the published prefix")
    out["entity_id_documented_alias"] = (
        (out["entity_id_raw"] & 0x3FFF) | 0x4000
        if out["entity_id_raw"] > 1_000_000 else out["entity_id_raw"]
    )
    meta["schema_revision_note"] = (
        "Sequential mask/description/u32 NPC/state/position/heading/HP prefix replaces "
        "the earlier three-byte NPC and marker search. Resources and initial abnormals follow "
        "their common-state layouts; parent guild and faction remain unassigned."
    )
    meta["field_meanings"].update(
        resources="13 signed raw point values of the spawned entity; labels from community common-state writer",
        relationship_entity_raw="raw relationship enum; not faction or race, no race inferred",
        parent_entity_id_raw="explicit signed parent key under outer mask bit4, not a heuristic owner scan",
        abnormals="effects present on the spawned entity at appearance, not necessarily newly cast",
        abnormal_range_base="effect range-base coordinates; never automatically move its caster or parent",
        aggressive_raw="packed boolean sharing status bool storage; not faction",
    )
    # A bad new suffix must not erase the already validated spawn position/HP.
    start, saved_offsets, prefix_fields = r.pos, r.offsets.copy(), out.copy()
    try:
        return _spawn_tail(r, out, meta)
    except DecodeError as exc:
        r.pos, r.offsets = start, saved_offsets
        out.clear()
        out.update(prefix_fields)
        meta["tail_decode_error"] = str(exc)
        return "spawn tail rejected; validated prefix through HP preserved"


def _heading(r: _Reader, out: dict[str, Any]) -> None:
    out["heading_u16_raw"] = r.u16("heading_u16_raw")
    out["heading_degrees"] = out["heading_u16_raw"] * 360 / 65536


def _movement(r: _Reader, op: str, out: dict[str, Any], meta: dict[str, Any]) -> str | None:
    _entity(r, out)
    meta["field_meanings"]["position"] = "position of entity_id_raw only"
    if op == "46 37":
        out["height_z"] = r.number("f", "height_z")
        out["unit"] = "game_world_unit"
        meta["schema_warnings"].append(
            "reference associates height with own character in 333/337 records; use entity id"
        )
        return None
    out["flags_raw"] = flags = r.u8("flags_raw")
    if op == "1A 37":
        out["unknown_before_position_raw"] = r.u8("unknown_before_position_raw")
        if flags & 1:
            out["optional_before_position_raw"] = r.u8("optional_before_position_raw")
    elif op == "1E 37" and flags & 1:
        out["optional_before_position_raw"] = r.u8("optional_before_position_raw")
    elif op in ("3E 37", "3F 37", "40 37"):
        out["unknown_before_position_raw"] = r.u8("unknown_before_position_raw")
    out["position"] = r.position("position")
    out["position_subject"] = "entity_id_raw"
    if op == "3C 37":
        out["yaw_raw"] = r.number("f", "yaw_raw")
        return "documented relocation prefix only; flags and remaining bytes not interpreted"
    if op in ("3E 37", "3F 37", "40 37"):
        out["unknown_after_position_raw"] = r.u16("unknown_after_position_raw")
        return None
    _heading(r, out)
    if op == "1A 37" and flags & 0x0C:
        out["optional_tail_hex"] = r.take(9, "optional_tail_hex").hex()
    elif op == "1E 37":
        out["velocity"] = {
            axis: r.number("f", "velocity." + axis) for axis in ("x", "y", "z")
        }
        out["velocity"]["unit"] = "game_world_unit_per_second"
        if flags & 0x14:
            out["optional_tail_raw"] = r.u8("optional_tail_raw")
    return None


def _parse(r: _Reader, op: str, out: dict[str, Any], meta: dict[str, Any]) -> str | None:
    if op == "00 36":
        out["server_epoch_ms_raw"] = r.u64("server_epoch_ms_raw")
    elif op == "03 36":
        r.constant(0, "reserved[0]")
        r.constant(0, "reserved[1]")
        out["server_uptime_ms_raw"] = r.u64("server_uptime_ms_raw")
        out["server_epoch_ms_raw"] = r.u64("server_epoch_ms_raw")
    elif op == "41 36":
        return _spawn(r, out, meta)
    elif op == "42 36":
        _entity(r, out)
        out["reason_raw"] = r.varint("reason_raw")
        out["despawn_act_raw"] = r.varint("despawn_act_raw")
        out["despawn_act"] = {
            1: "already_dead_when_loaded", 3: "body_removed_after_combat_death",
            7: "left_area",
        }.get(out["despawn_act_raw"])
        meta["field_meanings"]["despawn_act"] = "despawn is not the time of death"
    elif op == "4A 36":
        _entity(r, out)
        out["stat_count_raw"] = r.varint("stat_count_raw")
        if out["stat_count_raw"] > max(0, (len(r.data) - r.pos - 8) // 6):
            raise DecodeError("stat count exceeds rows plus required eight-byte trailer")
        out["stats"] = []
        for i in range(out["stat_count_raw"]):
            prefix = f"stats[{i}]."
            out["stats"].append({
                "stat_id_raw": r.u16(prefix + "stat_id_raw"),
                "value_i32_raw": int(r.number("i", prefix + "value_i32_raw")),
                "name": None, "unit": None,
            })
        out["trailer_stat_193_repeat_raw"] = int(r.number("i", "trailer_stat_193_repeat_raw"))
        out["trailer_zero_raw"] = r.u32("trailer_zero_raw")
        row_193_values = [stat["value_i32_raw"] for stat in out["stats"] if stat["stat_id_raw"] == 193]
        out["stat_193_present"] = bool(row_193_values)
        if out["trailer_stat_193_repeat_raw"] != (row_193_values[-1] if row_193_values else 0):
            raise DecodeError("stat trailer does not repeat row 193, or zero when absent")
        if out["trailer_zero_raw"] != 0:
            raise DecodeError("stat trailer final u32 is not the documented zero")
        meta["schema_confidence"] = "community_stat_table_layout_checked_on_local_capture"
        meta["field_meanings"]["stats"] = (
            "raw stat IDs and signed values; no stat names or units inferred"
        )
        meta["field_meanings"]["trailer_stat_193_repeat_raw"] = (
            "repeat of row 193 when present, otherwise zero; absent row does not imply character HP zero"
        )
        return None
    elif op == "1C 56":
        _entity(r, out)
        out["item_level_raw"] = r.u32("item_level_raw")
        out["changed_slot_count_raw"] = r.varint("changed_slot_count_raw")
        out["unit"] = "item_level"
        if out["changed_slot_count_raw"]:
            out["first_changed_slot_raw"] = r.u8("first_changed_slot_raw")
            return "item level and first slot only; item records before/after not documented"
    elif op.endswith(" 37"):
        return _movement(r, op, out, meta)
    return None


def decode_additional(opcode: str, body: bytes) -> dict[str, Any] | None:
    """Return an aion_effects-compatible envelope, or None if not supported.

    On malformed input, tentative values are in partial_fields, never fields.
    Partial denotes a readable prefix/located fields, not a fully known record.
    """
    try:
        raw_op = bytes.fromhex(opcode)
        op = raw_op.hex(" ").upper()
    except (TypeError, ValueError):
        return None
    if len(raw_op) != 2 or op not in EVENT_TYPES:
        return None
    if not isinstance(body, (bytes, bytearray, memoryview)):
        raise TypeError("body must be bytes-like, excluding the opcode")
    data = bytes(body)
    result: dict[str, Any] = {
        "opcode": op, "event_type": EVENT_TYPES[op], "decode_status": "malformed",
        "fields": {}, "field_offsets": {}, "body_bytes": len(data),
        "body_hex": data.hex(), "bytes_read": 0, "trailing_hex": data.hex(),
        "error": None, "partial_reason": None, "source": SOURCE,
        "schema_date": SCHEMA_DATE, "schema_status": "community_documentation",
        "schema_confidence": "community_verified_claim", "schema_warnings": [],
        "field_meanings": {},
    }
    if op in ("41 36", "4A 36"):
        result.update(
            source=A2KIT_PARSE_SOURCE, schema_date="2026-10-20",
            schema_checked_on="2026-12-08",
            schema_status="community_parser_layout_checked_on_local_capture",
            documentation_sources=[A2KIT_PARSE_SOURCE, A2KIT_READER_SOURCE]
                + ([A2KIT_WORLD_SOURCE, A2CORE_PLAYER_SOURCE, A2CORE_NPC_SOURCE,
                    A2CORE_BOOL_SOURCE, HELPER_TAIL_SOURCE] if op == "41 36" else []),
            source_region_validation="public parser plus this local sample; no cross-region guarantee",
        )
    reader, fields = _Reader(data), {}
    try:
        reason = _parse(reader, op, fields, result)
        result["fields"] = fields
        result["decode_status"] = "partial" if reason or reader.pos < len(data) else "decoded"
        result["partial_reason"] = reason or (
            "uninterpreted trailing bytes" if reader.pos < len(data) else None
        )
    except DecodeError as exc:
        result["error"] = str(exc)
        result["partial_fields"] = fields
    result.update(bytes_read=reader.pos, trailing_hex=data[reader.pos:].hex(),
                  field_offsets=reader.offsets)
    return result
