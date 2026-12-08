"""Offline map-transition messages, without assigning a current map or actor.

Only locally corroborated forms are complete: preparation with empty variable
groups, empty environment lists and instance stages. Destination coordinates
are not an observation of player movement.
Offsets start at body byte zero, after the opcode. No catalogue is consulted.
"""
from __future__ import annotations

from typing import Any

try:
    from .aion_effects import DecodeError, _Reader
except ImportError:
    from aion_effects import DecodeError, _Reader


A2CORE_PIN = "2b5f72c141da5f123fafa9734750bbab57a11929"
A2CORE = f"https://github.com/Addiboii/A2Core/blob/{A2CORE_PIN}/"
SOURCE = A2CORE + "server/Aion.Protocol/Native/GamePackets.cs#L289"
AVION = "https://github.com/void-cx/avion2/blob/ade3d8727928daa4d9492a838227a42bc57e50d5/"
FORMATS = {"21 36": "map_transition_prepared", "01 40": "map_environment_state",
           "02 40": "map_environment_setting", "00 61": "instance_stage"}
SOURCES = {"21 36": SOURCE,
           "01 40": A2CORE + "server/Aion.World/GameSession.Instances.cs#L116",
           "02 40": A2CORE + "server/Aion.World/GameSession.Instances.cs#L116",
           "00 61": AVION + "src/Avion2.Protocol/Parsers/RecordParsers.cs#L621"}


class _TypedReader(_Reader):
    """Keep a failed scalar outside the validated prefix and its typed spans."""
    def __init__(self, data: bytes):
        super().__init__(data)
        self.types: dict[str, str] = {}

    def number(self, fmt: str, name: str) -> int | float:
        start = self.pos
        try:
            value = super().number(fmt, name)
        except DecodeError:
            self.pos = start
            self.offsets.pop(name, None)
            raise
        self.types[name] = {"B": "u8", "i": "i32", "I": "u32", "q": "i64", "f": "f32"}[fmt]
        return value

    def varint(self, name: str) -> int:
        start = self.pos
        try:
            value = super().varint(name)
        except DecodeError:
            self.pos = start
            self.offsets.pop(name, None)
            raise
        self.types[name] = "varint_u32"
        return value


def _prepare(r: _TypedReader, fields: dict[str, Any]) -> str | None:
    fields["ticket_raw"] = r.number("i", "ticket_raw")
    fields["target_map_id"] = r.number("i", "target_map_id")
    fields["game_time_raw"] = r.i64("game_time_raw")
    fields["target_position"] = position = {
        "unit": "game_world_unit", "axes": "x_y_horizontal_z_up"}
    for axis in ("x", "y", "z"):
        position[axis] = r.number("f", "target_position." + axis)
    fields["target_direction_raw"] = r.number("f", "target_direction_raw")
    fields["reason_raw"] = r.u8("reason_raw")
    fields["environment_state_raw"] = r.u8("environment_state_raw")
    fields["environment_start_time_raw"] = r.i64("environment_start_time_raw")
    fields["group_environment_state_count"] = r.varint("group_environment_state_count")
    if fields["group_environment_state_count"]:
        return "nonempty group environment states lack locally validated wire widths; suffix retained raw"
    fields["teleport_effect_id_raw"] = r.u8("teleport_effect_id_raw")
    fields["cutscene_byte_length"] = r.varint("cutscene_byte_length")
    if fields["cutscene_byte_length"]:
        return "nonempty cutscene form is documented but not locally validated; string and suffix retained raw"
    fields["cutscene_raw"] = r.take(0, "cutscene_raw").decode("utf-8")
    r.types["cutscene_raw"] = "utf8"
    fields["inform_type_raw"] = r.u8("inform_type_raw")
    return None


def _entering(r: _TypedReader, fields: dict[str, Any]) -> None:
    fields["entering_raw"] = r.u8("entering_raw")
    if fields["entering_raw"] not in (0, 1):
        raise DecodeError("entering_raw: expected boolean byte 0 or 1")


def _environment(r: _TypedReader, fields: dict[str, Any]) -> str | None:
    fields["map_id_raw"] = r.number("i", "map_id_raw")
    fields["environment_state_raw"] = r.u8("environment_state_raw")
    fields["environment_start_time_raw"] = r.i64("environment_start_time_raw")
    _entering(r, fields)
    fields["environment_state_info_count"] = r.varint("environment_state_info_count")
    if fields["environment_state_info_count"]:
        return "nonempty map environment-state list lacks locally validated widths; suffix retained raw"
    return None


def _setting(r: _TypedReader, fields: dict[str, Any]) -> str | None:
    fields["map_id_raw"] = r.number("i", "map_id_raw")
    fields["environment_setting_count"] = r.varint("environment_setting_count")
    if fields["environment_setting_count"]:
        return "nonempty map environment-setting list lacks locally validated widths; suffix retained raw"
    _entering(r, fields)
    return None


def _stage(r: _TypedReader, fields: dict[str, Any]) -> None:
    fields["instance_id_raw"] = r.u32("instance_id_raw")
    fields["stage_raw"] = r.u8("stage_raw")
    fields["stage_from_time_raw"] = r.i64("stage_from_time_raw")
    fields["stage_to_time_raw"] = r.i64("stage_to_time_raw")


def decode_additional(opcode: str, body: bytes) -> dict[str, Any] | None:
    """Decode a supported S2C location-context form, or return None for another opcode.

    Unknown variable branches and extra suffixes are partial, never consumed by
    searching for a later marker. A truncated/noncanonical/nonfinite field is
    malformed; reliable preceding scalars remain only in partial_fields.
    Result status 'decoded' alone does not confirm arrival or client readiness.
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
    result: dict[str, Any] = {
        "opcode": op, "event_type": FORMATS[op], "decode_status": "malformed",
        "structured_domain": "location_transition",
        "subject_scope": "connection_location_context_not_automatic_current_map",
        "fields": {}, "field_offsets": {}, "field_wire_types": {},
        "body_bytes": len(data), "body_hex": data.hex(), "bytes_read": 0,
        "trailing_hex": data.hex(), "error": None, "partial_reason": None,
        "source": SOURCES[op], "schema_checked_on": "2026-12-08",
        "schema_status": "community_native_writer_correlated_with_local_wire_form",
        "schema_confidence": "observed_empty_group_empty_cutscene_variant",
        "semantic_confidence": "direct_raw_values_with_community_transition_meaning",
        "location_documentation": {
            "source": SOURCES[op], "source_commit": A2CORE_PIN,
            "source_date": "2026-10-30",
            "wire_types_source": A2CORE + "server/Aion.Protocol/Native/PacketWriter.cs#L35",
            "field_order_source": A2CORE + "tools/packet_structs.py#L3431",
            "source_name": "PrepareEnterMap_NT", "source_opcode": "0x3621",
            "validation_scope": "one Global project capture on 2026-12-08; no universal client/region guarantee",
        },
        "field_meanings": {
            "target_map_id": "destination to load according to community writer; not confirmed current map",
            "target_position": "proposed map-entry coordinates; not actor position or movement observation",
            "ticket_raw": "connection-local enter-map ticket; not a combat entity or persistent identity",
            "game_time_raw": "raw i64 game time; unit and clock correlation not established here",
            "reason_raw": "raw reason enum; no faction or hostility inference",
            "environment_state_raw": "raw environment state enum, not a local-world readiness flag",
            "teleport_effect_id_raw": "community TeleportEffect.dat identifier; no local catalogue mapping applied",
        },
        "schema_warnings": [
            "A preparation message establishes a transition target, not completed arrival or a current-map epoch.",
            "Never apply this target retroactively, to another TCP stream, or to all entities without a reviewed state rule.",
            "Destination XYZ must not be emitted as observed entity movement.",
            "Only empty group-environment and cutscene branches are locally validated; other forms stay partial.",
            "Enum bytes are retained raw; values observed as zero are not imposed as universal protocol constants.",
        ],
    }
    if op != "21 36":
        result["schema_confidence"] = "observed_empty_environment_lists_or_fixed_instance_stage"
        result["location_documentation"].update(
            source_name={"01 40": "MapEnvState_NT", "02 40": "MapEnvSetting_NT",
                         "00 61": "InstanceStage/community_parser"}[op],
            source_opcode="0x" + wire[::-1].hex(),
            field_order_source=SOURCES[op],
        )
        result["field_meanings"] = {
            "map_id_raw": "map named by environment message; current-map projection requires a separate reviewed correlation rule",
            "entering_raw": "byte 0/1 enter-map flag from community layout; not a client acknowledgement",
            "environment_state_raw": "state can change inside a map; this field alone is not a map-change signal",
            "environment_start_time_raw": "raw i64; not reception or arrival time",
        }
        result["schema_warnings"] = [
            "Environment and stage observations have connection scope; no actor, faction or position is inferred.",
            "01 40 can occur mid-instance; a map id alone does not establish a new location epoch.",
            "No client UI state or loading acknowledgement is decoded here.",
            "Nonempty environment lists remain partial; no marker scanning or guessed skipping is used.",
        ]
    if op == "00 61":
        result["schema_status"] = "community_parser_correlated_with_local_fixed_width_records"
        result["location_documentation"].update(
            source_commit="ade3d8727928daa4d9492a838227a42bc57e50d5",
            source_date="2026-11-15", wire_types_source=SOURCES[op],
        )
        result["field_meanings"] = {
            "instance_id_raw": "u32 identifier; AVION calls it map, A2Core dungeon; no current-map interpretation adopted",
            "stage_raw": "raw stage enum; no arrival/completion state inferred",
            "stage_from_time_raw": "i64 as read by AVION parser; community Unix-ms label is not applied as arrival time",
            "stage_to_time_raw": "i64 as read by AVION parser; zero is retained raw, without deriving lifecycle state",
        }
        result["schema_warnings"].append(
            "Local bodies have21 bytes. A2Core's candidate dungeon-stage writer appends a further byte; that22-byte layout is not adopted.")
    reader, fields = _TypedReader(data), {}
    try:
        reason = {"21 36": _prepare, "01 40": _environment, "02 40": _setting, "00 61": _stage}[op](reader, fields)
        if not reason and reader.pos != len(data):
            reason = "unexpected suffix after validated transition structure; retained raw"
        result.update(fields=fields, decode_status="partial" if reason else "decoded", partial_reason=reason)
    except DecodeError as exc:
        result.update(error=str(exc), partial_fields=fields)
    result.update(bytes_read=reader.pos, trailing_hex=data[reader.pos:].hex(),
                  field_offsets=reader.offsets, field_wire_types=reader.types)
    return result
