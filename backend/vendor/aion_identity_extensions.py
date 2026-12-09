"""Conservative race/faction prefix extension; offline and stateless.

Only CharDetail masks 0x37/0x3F (33 36) and CharDesc masks 0x07/0x17
(45 36) are admitted. Race and gender are separate u8 fields. No server-id fallback,
name search, class inference, hostility inference or entity propagation occurs.
The original identity prefix and unknown-byte alias remain available.
"""
from __future__ import annotations

from typing import Any

try:
    from .aion_effects import decode_event as decode_prefix
except ImportError:
    from aion_effects import decode_event as decode_prefix


A2CORE_PIN = "2b5f72c141da5f123fafa9734750bbab57a11929"
FLOW_PIN = "4c86d54ea993a2f9cdee1b0a23cef2ca7f72c228"
A2CORE_ROOT = f"https://github.com/Addiboii/A2Core/blob/{A2CORE_PIN}/"
FLOW_ROOT = f"https://github.com/cloris-chan/Aion2Flow/blob/{FLOW_PIN}/"
RACE_NAMES = {1: "Elyos", 2: "Asmodian"}
RACE_ENUM_NAMES = {1: "Light", 2: "Dark"}
REVIEWED_MASKS = {"33 36": (0x37, 0x3F), "45 36": (0x07, 0x17)}


def decode_additional(opcode: str, body: bytes) -> dict[str, Any] | None:
    """Return the compatible prefix envelope, or None for another opcode.

    Unknown masks retain the original prefix, without newly interpreted fields.
    Unknown race codes retain their raw byte but have null faction labels. A
    truncated 45 36 extension retains the valid legacy prefix and both bytes
    stay in the raw tail. Every span is relative to the body, excluding opcode.
    """
    try:
        wire = bytes.fromhex(opcode)
    except (TypeError, ValueError):
        return None
    op = wire.hex(" ").upper()
    if op not in ("33 36", "45 36"):
        return None
    result = decode_prefix(op, body)
    if result["decode_status"] not in ("decoded", "partial"):
        return result
    data = bytes(body)
    fields = result["fields"]
    expected_mask = REVIEWED_MASKS[op][0]
    source = A2CORE_ROOT + (
        "server/Aion.Protocol/Native/GamePackets.cs#L325"
        if op == "33 36" else "server/Aion.Protocol/Native/PlayerPackets.cs#L141"
    )
    result["identity_extension_documentation"] = {
        "source": source,
        "source_commit": A2CORE_PIN,
        "source_date": "2026-10-30",
        "checked_on": "2026-12-08",
        "schema_status": "community_native_writer_correlated_with_local_wire_prefix",
        "schema_confidence": "observed_prefix_variant_with_community_enum_mapping",
        "variant": "CharDetail_mask_37" if op == "33 36" else "CharDesc_mask_07",
        "required_mask2_raw": expected_mask,
        "mapping_source": A2CORE_ROOT + "server/Aion.Protocol/Native/PlayerPackets.cs#L24",
        "mapping_corroboration": FLOW_ROOT + "src/Aion2Flow.Capture/Streams/PacketFactionMapper.cs#L7",
        "sources": [source, A2CORE_ROOT + "tools/packet_structs.py#L3701",
                    A2CORE_ROOT + "tools/packet_structs.py#L3746"],
        "validation_scope": "one Global capture on 2026-12-08; no universal region/version guarantee",
        "limits": [
            "Direct byte is race/faction, not gender, team or hostility.",
            "Enum mapping 1 Light/Elyos, 2 Dark/Asmodian is community sourced; other codes stay unlabeled.",
            "No faction is inferred from server id, class, shared combat or other entities.",
            "Own gender is outside this minimal extension and remains in the raw tail.",
        ],
    }
    actual_mask = fields.get("mask2_raw")
    if actual_mask not in REVIEWED_MASKS[op]:
        result["identity_extension_status"] = "unsupported_mask_preserved_prefix"
        return result
    if actual_mask != expected_mask:
        # Flow explicitly admits these two additional name/identity prefixes.
        # Keep the sequential base reader: do not copy Flow's preamble scan or
        # server-derived faction fallback. The additional bits remain uninterpreted.
        variant_source = FLOW_ROOT + "src/Aion2Flow.Protocol/Packets/" + (
            "Packet3336NicknameParser.cs#L12" if op == "33 36"
            else "Packet4536PcMetadataParser.cs#L52"
        )
        documentation = result["identity_extension_documentation"]
        documentation.update(
            source=variant_source,
            source_commit=FLOW_PIN,
            source_date="2026-12-02",
            checked_on="2026-12-09",
            schema_status="community_parser_prefix_correlated_with_local_wire_prefix",
            variant="CharDetail_mask_3F" if op == "33 36" else "CharDesc_mask_17",
            required_mask2_raw=actual_mask,
            validation_scope="Global capture on 2026-12-09; exact observed prefix only, no universal region/version guarantee",
        )
        documentation["sources"].append(variant_source)
        documentation["limits"].extend([
            "Additional mask bits are not interpreted as hostility, PVP mode or faction.",
            "Only the identity prefix is admitted; later positions and optional suffix fields are not decoded.",
            "Flow preamble scanning and server-ID faction fallback are not adopted.",
        ])
    if op == "33 36":
        code = fields["unknown_byte_after_class_raw"]
        span = result["field_offsets"]["unknown_byte_after_class_raw"].copy()
        gender, gender_span = None, None
    else:
        offset = result["bytes_read"]
        if offset + 2 > len(data):
            result["identity_extension_status"] = "truncated_extension_preserved_prefix"
            result["extension_error"] = "race and gender require two bytes after class"
            return result
        code, gender = data[offset:offset+2]
        span = {"offset": offset, "length": 1}
        gender_span = {"offset": offset + 1, "length": 1}
        # An alias makes both layouts comparable while retaining raw evidence.
        fields["unknown_byte_after_class_raw"] = code
        result["field_offsets"]["unknown_byte_after_class_raw"] = span.copy()
        result["bytes_read"] = offset + 2
        result["trailing_hex"] = data[offset+2:].hex()
    fields.update(faction_code_raw=code, faction_id_raw=code,
                  faction_name=RACE_NAMES.get(code),
                  faction_enum_name=RACE_ENUM_NAMES.get(code), gender_code_raw=gender)
    result["field_offsets"]["faction_code_raw"] = span.copy()
    result["field_offsets"]["faction_id_raw"] = span.copy()
    if gender_span is not None:
        result["field_offsets"]["gender_code_raw"] = gender_span
    result["identity_extension_status"] = "interpreted_prefix"
    result["partial_reason"] = "validated identity race prefix only; later fields remain raw"
    # This extension never claims that the remainder of an appearance is read.
    result["decode_status"] = "partial"
    return result
