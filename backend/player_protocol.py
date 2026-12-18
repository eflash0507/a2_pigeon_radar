"""Small presence adapter over pinned, unmodified Aion2 readers.

47 36 and the reviewed 45/17 match side are beta-local extensions.
The source SSOT 1.6.2 retains nominal race. No hostility inference is performed.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import sys

try:
    from .player_activity import decode_activity_record
    from .player_health import decode_health_record
    from .player_appearance import appearance_and_server, appearance_from_body
    from .vendor.aion_effects import DecodeError, _Reader
    from .vendor.aion_identity_extensions import decode_additional as identity
    from .vendor.aion_location_formats import decode_additional as location
except ImportError:
    from player_activity import decode_activity_record
    from player_health import decode_health_record
    from player_appearance import appearance_and_server, appearance_from_body
    from vendor.aion_effects import DecodeError, _Reader
    from vendor.aion_identity_extensions import decode_additional as identity
    from vendor.aion_location_formats import decode_additional as location

CLASS_SOURCE = (
    'https://github.com/void-cx/avion2/blob/'
    'ade3d8727928daa4d9492a838227a42bc57e50d5/docs/PROTOCOL.md#L1459-L1468'
)
REMOVE_SOURCE = (
    'https://github.com/Addiboii/A2Core/blob/'
    '2b5f72c141da5f123fafa9734750bbab57a11929/'
    'server/Aion.Protocol/Native/PlayerPackets.cs#L202-L208'
)
SIDE_SOURCE = (
    'https://github.com/SkeeveAN/Aion-DPS-Meter/blob/'
    'ba56069f6365a363eb0cdee22ec5fad86614ed83/'
    'Client/Aion2/Protocol/Aion2FrameDecoder.cs#L2838-L2851'
)
CLASS_RANGES = (
    (5, 8, 'gladiator'),
    (9, 12, 'templar'),
    (13, 16, 'ranger'),
    (17, 20, 'assassin'),
    (21, 24, 'elementalist'),
    (25, 28, 'sorcerer'),
    (29, 32, 'cleric'),
    (33, 36, 'chanter'),
    (45, 48, 'fighter'),
)


class ProtocolError(ValueError):
    """A presence record is malformed or uses an unsupported variant."""


def verify_vendor(directory=None) -> dict:
    """Check reproducibility of the seven pinned copies before capture."""
    if directory is None:
        directory = Path(sys.modules[identity.__module__].__file__).resolve().parent
    directory = Path(directory)
    try:
        manifest_bytes = (directory / 'manifest.json').read_bytes()
        manifest = json.loads(manifest_bytes)
        expected = {
            'aion_effects.py', 'aion_identity_extensions.py',
            'aion_location_formats.py', 'inspect_aion_capture.py',
            'aion_player_appearance.py',
            'protocol_contract.json', 'pipeline.pseudo',
        }
        entries = manifest['files']
        if (
            manifest.get('schemaVersion') != 1
            or manifest.get('upstreamContract') != '1.6.2'
            or len(entries) != 7
            or {entry['file'] for entry in entries} != expected
        ):
            raise ProtocolError('unexpected vendor manifest')
        for entry in entries:
            actual_hash = hashlib.sha256((directory / entry['file']).read_bytes()).hexdigest()
            if actual_hash != entry['sha256']:
                raise ProtocolError('vendor hash mismatch: ' + entry['file'])
        return {
            'filesVerified': 7,
            'contract': '1.6.2',
            'manifestSha256': hashlib.sha256(manifest_bytes).hexdigest(),
        }
    except (OSError, ValueError, TypeError, KeyError) as exc:
        raise ProtocolError('vendor integrity check failed: ' + str(exc)) from exc


def class_key(code: int) -> str:
    return next(
        (key for first, last, key in CLASS_RANGES if first <= code <= last),
        'unknown',
    )


def decode_player_record(opcode: str, body: bytes, *, include_server=False) -> dict | None:
    if not isinstance(body, (bytes, bytearray, memoryview)):
        raise ProtocolError('body must be bytes-like')
    try:
        wire = bytes.fromhex(opcode)
    except (ValueError, TypeError) as exc:
        raise ProtocolError('invalid opcode') from exc
    if len(wire) != 2:
        raise ProtocolError('opcode requires two bytes')
    op = wire.hex(' ').upper()
    if op == '00 8D':
        return decode_health_record(op, bytes(body))
    if op not in ('33 36', '45 36', '47 36', '21 36'):
        return decode_activity_record(op, bytes(body))
    raw = bytes(body)
    try:
        if op == '47 36':
            reader = _Reader(raw)
            entity = reader.varint('entity')
            reason = reader.u8('reason')
            effect = reader.u8('effect')
            if entity <= 0 or effect >= 128 or reader.pos != len(raw):
                raise ProtocolError('unsupported 47 36 variant')
            return {
                'type': 'remove', 'entityId': entity,
                'reasonCode': reason, 'effectCode': effect,
            }
        if op == '21 36':
            parsed = location(op, raw)
            if parsed is None or parsed['decode_status'] != 'decoded':
                raise ProtocolError('unvalidated map preparation')
            return {'type': 'reset', 'reason': 'map_preparation'}
        parsed = identity(op, raw)
        if (
            parsed is None
            or parsed['decode_status'] not in ('partial', 'decoded')
            or parsed.get('identity_extension_status') != 'interpreted_prefix'
        ):
            raise ProtocolError('unvalidated identity prefix')
        fields = parsed['fields']
        entity = fields.get('entity_id_raw')
        name = fields.get('character_name')
        code = fields.get('class_code_raw')
        faction = fields.get('faction_code_raw')
        if (
            type(entity) is not int or entity <= 0
            or not isinstance(name, str) or not name
            or type(code) is not int or not 0 <= code <= 0xffffffff
            or type(faction) is not int or not 0 <= faction <= 255
        ):
            raise ProtocolError('invalid player identity fields')
        event = {
            'type': 'self' if op == '33 36' else 'upsert',
            'entityId': entity, 'name': name, 'factionCode': faction,
            'classCode': code, 'classKey': class_key(code),
        }
        if op == '45 36' and fields['mask2_raw'] == 0x17:
            # ABY-SIDE-01: exact observed variant, never a scan or generic mask bit.
            offset = parsed['field_offsets']['gender_code_raw']['offset'] + 1
            if offset >= len(raw):
                raise ProtocolError('truncated 45 36 match side')
            side_raw = raw[offset]
            side = side_raw & 7
            event.update(nominalFactionCode=faction, abyssSideRaw=side_raw)
            if side in (1, 2):
                event['factionCode'] = side
        # Only the main reader needs these internal fields. Keep the historical
        # event shape for the autonomous diagnostic and raw replay tools.
        if include_server and op == '33 36':
            event['serverId'] = fields.get('server_id_raw')
        if include_server and 'abyssSideRaw' in event:
            event['appearance'], event['abyssServerId'] = appearance_and_server(raw)
        elif op == '45 36':
            event['appearance'] = appearance_from_body(raw)
        return event
    except (DecodeError, IndexError, KeyError) as exc:
        raise ProtocolError(str(exc)) from exc
