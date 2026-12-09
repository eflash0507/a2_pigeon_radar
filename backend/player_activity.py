"""Optional activity notifications; unsupported variants never invalidate presence.

Each event carries only an update, never an identity. The roster decides whether
its entity is currently known in this flow and epoch. No timer infers an exit.
"""
from __future__ import annotations

try:
    from .vendor.aion_effects import DecodeError, _Reader, decode_event
except ImportError:
    from vendor.aion_effects import DecodeError, _Reader, decode_event


# Reviewed layouts: AVION2 movement readers, A2Core flying packets and Questlog
# MoveStop reader. 1A uses a u8 mask and mandatory state, not A2Core's u16 writer.
# No local-coordinate or unreviewed forward-movement variants are accepted.
MOVEMENT_MASKS = {
    '1A 37': 0x0d, '1B 37': 0x05, '1C 37': 0x05, '1D 37': 0x2f,
    '20 37': 0x0b, '28 37': 0x07, '29 37': 0x03, '2A 37': 0x1f,
}
FORWARD_MASKS = {'2E 37': (0x33, 0x73), '2F 37': (0, 2)}


def _vector(reader, name):
    for axis in 'xyz':
        reader.number('f', name + '.' + axis)


def _movement(opcode: str, body: bytes) -> dict | None:
    reader = _Reader(body)
    entity = reader.varint('entity')
    flags = reader.u8('flags')
    if entity == 0:
        return None
    if opcode in FORWARD_MASKS:
        if flags not in FORWARD_MASKS[opcode]:
            return None
        if opcode == '2E 37':
            reader.number('i', 'skill')
            reader.u8('state')
        _vector(reader, 'position')
        _vector(reader, 'movement_vector')
        reader.number('f', 'rotation')
        if opcode == '2E 37':
            reader.number('i', 'target')
            _vector(reader, 'target_offset')
        if flags & (0x40 if opcode == '2E 37' else 2):
            reader.constant(1, 'control')
        # A skill displacement supersedes the older movement observation, but
        # does not prove either flight or ground movement in the reviewed data.
        flying = None
    else:
        if flags & ~MOVEMENT_MASKS[opcode]:
            return None
        if opcode == '1A 37':
            state = reader.u8('state')
            if flags & 1:
                reader.u8('substate')
            _vector(reader, 'position')
            reader.u16('heading')
            if flags & 4 and reader.u8('penalty_on') not in (0, 1):
                return None
            if flags & 8:
                reader.i64('penalty_ms')
            # Explicit Stop0 exits wing flight; FlyingOnAirStop7 does not.
            # Other states stay unknown rather than inventing an enum mapping.
            flying = {0: False, 7: True}.get(state)
        elif opcode in ('1B 37', '1C 37', '1D 37'):
            if flags & 1:
                reader.u8('packed_state')
            if opcode == '1D 37':
                for axis, bit in zip('xyz', (2, 4, 8)):
                    if flags & bit:
                        reader.number('b', 'delta.' + axis)
            else:
                _vector(reader, 'position')
            reader.u16('heading')
            reader.u16('secondary_heading')
            if not flags & 1:
                reader.u8('packed_state')
            flying = False  # Ground movement family, not the packed raw byte.
        elif opcode == '20 37':
            for axis, bit in zip('xyz', (1, 2, 0)):
                if bit == 0 or flags & bit:
                    reader.number('b', 'delta.' + axis)
            reader.u16('heading')
            _vector(reader, 'velocity')
            if flags & 8:
                reader.u8('tail')
            flying = False  # Gravity/jump/fall is not wing flight.
        else:
            if flags & 1:
                reader.u8('packed_state')
            if opcode == '2A 37':
                for axis, bit in zip('xyz', (2, 4, 8)):
                    if flags & bit:
                        reader.number('b', 'delta.' + axis)
            else:
                _vector(reader, 'position')
            _vector(reader, 'velocity')
            reader.u16('heading')
            if opcode == '28 37' and flags & 2:
                reader.u8('mode')
            if not flags & 1 and (opcode != '2A 37' or flags & 16):
                reader.u8('packed_state')
            flying = True
    if reader.pos != len(body):
        return None
    return {'type': 'activity', 'entityId': entity, 'changes': {'isFlying': flying}}


def decode_activity_record(opcode: str, body: bytes) -> dict | None:
    if opcode in MOVEMENT_MASKS or opcode in FORWARD_MASKS:
        try:
            return _movement(opcode, body)
        except DecodeError:
            return None
    if opcode != '21 8D':
        return None
    decoded = decode_event(opcode, body)
    if decoded['decode_status'] != 'decoded':
        return None
    fields = decoded['fields']
    entity = fields['entity_id_raw']
    if not 0 < entity <= 0xffffffff:
        return None
    return {'type': 'activity', 'entityId': entity,
            'changes': {'inCombat': fields['in_combat']}}
