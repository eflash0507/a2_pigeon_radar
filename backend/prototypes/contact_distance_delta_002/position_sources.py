"""Read-only absolute position observations over previously reviewed decoders.

No live capture, identity binding, contact admission, distance, interpolation or
delta integration lives here. Bodies exclude their opcode/framing. The optional
journal record supplies receipt metadata only; its decoded values are not trusted.

Full consumption is required for movement/buff layouts. Two established bounded
prefixes are explicit exceptions: 45 36 appearance and 3C 37 relocation (flags03).
Their partial suffix remains unvalidated and is reported in source.limitations.
No new wire format is introduced. Run this research with Python -B.
"""
from __future__ import annotations

from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path
import struct
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
OWN_OPS = frozenset(('1A 37', '1E 37', '2A 38', '2B 38'))
MOVE_OPS = frozenset(('1B 37', '1C 37', '2E 37', '2F 37', '3C 37'))
FLIGHT_OPS = frozenset(('28 37', '29 37'))
# Source-described fixes have no message in the 14 indexed captures: not promoted
# into this tested extractor. They can be reviewed if a real fixture is available.
EXCLUDED_WITHOUT_LOCAL_FIXTURE = frozenset(('3E 37', '3F 37', '40 37'))
SUPPORTED_OPCODES = OWN_OPS | MOVE_OPS | FLIGHT_OPS | {'45 36'}


@lru_cache(maxsize=1)
def _readers():
    import own_character
    from vendor import aion_player_appearance
    from prototypes.contact_distance_delta_002 import aion_movement_extensions, flight_reader
    return SimpleNamespace(own=own_character, appearance=aion_player_appearance,
                           movement=aion_movement_extensions, flight=flight_reader)


def dependency_hashes():
    data = json.loads((HERE / 'manifest.json').read_text(encoding='utf-8'))
    rows = []
    for name, expected in data['files'].items():
        path = (ROOT / name).resolve()
        if not path.is_relative_to(ROOT):
            raise RuntimeError('Invalid packaged path')
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        rows.append(dict(path=name, sha256=actual, currentAppMatchesSnapshot=actual == expected))
    return rows


def _receipt(record):
    if record is None:
        return None
    value = record.get('capture_unix_seconds', record.get('timestamp', record.get('receivedAt')))
    return (value if type(value) in (int, float) and math.isfinite(value)
            and value >= 0 else None)


def _uleb32(data, offset):
    value = 0
    for index in range(5):
        byte = data[offset + index]
        if index == 4 and byte > 15:
            raise ValueError('entity ULEB overflow')
        value |= (byte & 127) << (7 * index)
        if byte < 128:
            if index and byte == 0:
                raise ValueError('nonminimal entity ULEB')
            return value, index + 1
    raise ValueError('unterminated entity ULEB')


def _observation(opcode, raw, entity, point, spans, entity_path, position_path,
                 kind, reader_path, *, status='decoded', consumed=None,
                 format_source=None, partial_reason=None, record=None):
    consumed = len(raw) if consumed is None else consumed
    if (type(consumed) is not int or not 0 <= consumed <= len(raw)
            or type(entity) is not int or not 0 < entity <= 0xffffffff):
        return None
    if status == 'decoded' and consumed != len(raw):
        return None
    fields = {}
    for key in (entity_path, *(position_path + '.' + axis for axis in 'xyz')):
        span = spans[key]
        offset, length = span['offset'], span['length']
        if (type(offset) is not int or type(length) is not int or offset < 0
                or length <= 0 or offset + length > consumed):
            return None
        fields[key] = {'offset': offset, 'length': length}
    entity_span = fields[entity_path]
    value, size = _uleb32(raw, entity_span['offset'])
    if (value, size) != (entity, entity_span['length']):
        return None
    coordinates = {}
    for axis in 'xyz':
        span = fields[position_path + '.' + axis]
        if span['length'] != 4:
            return None
        value = struct.unpack_from('<f', raw, span['offset'])[0]
        if (type(point[axis]) not in (int, float) or not math.isfinite(value)
                or value != point[axis]):
            return None
        coordinates[axis] = value
    limits = ['Receipt time is not simulation time; no continuous/current guarantee.',
              'No player identity, own binding, faction or presence is inferred.',
              'Units are uncalibrated game_world_unit; no metre conversion.']
    if status == 'partial':
        limits.append('Only the established absolute-position prefix is used; '
                      'the rest of this message is not fully validated.')
    return {'entityId': entity, 'coordinates': coordinates,
            'observationKind': kind, 'unit': 'game_world_unit',
            'source': {'opcode': opcode, 'direction': 'S2C', 'receivedAt': _receipt(record),
                       'bodySha256': hashlib.sha256(raw).hexdigest(),
                       'fieldOffsets': fields, 'entityPath': entity_path,
                       'positionPath': position_path, 'decodeStatus': status,
                       'bytesRead': consumed, 'bodyBytes': len(raw),
                       'uninterpretedBytes': len(raw) - consumed,
                       'formatSource': format_source, 'readerPath': reader_path,
                       'partialReason': partial_reason, 'limitations': limits}}


def extract_position(opcode: str, body: bytes, record: dict | None = None) -> dict | None:
    """One bounded absolute observation, or None for unsupported/malformed data.

    Explicit C2S records are refused. In the absence of direction metadata the
    caller must supply S2C bodies, as required by the source capture contract.
    A summon/NPC body, target point, transfer target or relative delta never
    becomes its owner's or the local character's coordinate here.
    """
    if (not isinstance(opcode, str) or not isinstance(body, (bytes, bytearray, memoryview))
            or len(body) > 65536 or (record is not None and not isinstance(record, dict))):
        return None
    try:
        wire = bytes.fromhex(opcode)
        opcode = wire.hex(' ').upper()
        if len(wire) != 2 or opcode not in SUPPORTED_OPCODES:
            return None
        if record is not None and record.get('direction') is not None:
            if record['direction'] not in ('S2C', 'server_to_client'):
                return None
        raw = bytes(body)
        readers = _readers()
        if opcode in OWN_OPS:
            # Frozen OWN-STATE-01 restricts gravity to observed mask11 and fully
            # consumes stop/buff records. It returns caster, never recipient.
            value = readers.own._position(opcode, raw)
            if value is None:
                return None
            entity, point, parsed, paths, kind = value
            return _observation(opcode, raw, entity, point, parsed['field_offsets'],
                                paths[0], paths[1].rsplit('.', 1)[0], kind,
                                'own_character.py',
                                format_source=parsed['source'], record=record)
        if opcode == '45 36':
            parsed = readers.appearance.decode_additional(opcode, raw)
            if parsed.get('identity_extension_status') != 'interpreted_prefix':
                return None
            fields = parsed['fields']
            point = fields.get('appearance_state', {}).get('position')
            if not isinstance(point, dict) or parsed['decode_status'] not in ('decoded', 'partial'):
                return None
            return _observation(opcode, raw, fields['entity_id_raw'], point,
                                parsed['field_offsets'], 'entity_id_raw', 'appearance_state.position',
                                'player_appearance', 'vendor/aion_player_appearance.py',
                                status=parsed['decode_status'], consumed=parsed['bytes_read'],
                                format_source=parsed['appearance_documentation']['source'],
                                partial_reason=parsed.get('partial_reason'), record=record)
        if opcode in FLIGHT_OPS:
            # Explicit production-format guard remains effective under Python -O;
            # the independent research reader supplies the raw spans afterwards.
            if readers.own.decode_activity_record(opcode, raw) is None:
                return None
            parsed = readers.flight.parse_movement({
                'decoded': {'opcode': opcode, 'body_hex': raw.hex()},
                'event_index': None, 'frame_number': None, 'tcp_stream': None,
                'capture_time_utc': None})
            fields = parsed['fields']
            return _observation(opcode, raw, fields['entity_id_raw'], fields['position_raw'],
                                parsed['field_offsets'], 'entity_id_raw', 'position_raw',
                                'flight_absolute', 'flight_reader.py',
                                consumed=parsed['bytes_read'],
                                format_source='radar_live_states_2026-12-09/flight/rapport.md', record=record)
        parsed = readers.movement.decode_additional(opcode, raw)
        fields = parsed['fields']
        partial = opcode == '3C 37' and parsed['decode_status'] == 'partial'
        if (parsed['decode_status'] != 'decoded' and not partial
                or fields.get('position_subject') != 'entity_id_raw'):
            return None
        if opcode == '3C 37' and fields.get('flags_raw') != 3:
            return None
        kind = 'relocation' if opcode == '3C 37' else 'absolute_movement'
        return _observation(opcode, raw, fields['entity_id_raw'], fields['position'],
                            parsed['field_offsets'], 'entity_id_raw', 'position', kind,
                            'aion_movement_extensions.py',
                            status=parsed['decode_status'], consumed=parsed['bytes_read'],
                            format_source=parsed['source'],
                            partial_reason=parsed.get('partial_reason'), record=record)
    except (ValueError, TypeError, KeyError, IndexError, AssertionError, struct.error, OverflowError):
        return None
