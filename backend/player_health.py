"""Optional 00 8D health updates for already-present players.

PLAYER-LIVE-HEALTH-01: HP0 and MaxHP7, confirmed against pinned A2Core,
Questlog and Global captures. This reader never supplies identity or presence.
Unknown semantic values clear only their field; malformed bodies are ignored.
"""
from __future__ import annotations

try:
    from .vendor.aion_effects import DecodeError, _Reader
except ImportError:
    from vendor.aion_effects import DecodeError, _Reader


MAX_HEALTH_VALUE = 0xffffffff


def decode_health_record(opcode: str, body: bytes) -> dict | None:
    if opcode != '00 8D':
        return None
    reader = _Reader(body)
    changes = {}
    try:
        entity = reader.varint('entity')
        mask = reader.u8('mask')
        if entity == 0 or mask not in (1, 2, 3):
            return None
        for bit, kind, width in ((1, 'i', 4), (2, 'q', 8)):
            if not mask & bit:
                continue
            count = reader.varint('count')
            if not 1 <= count <= 128 or count * (1 + width) > len(body) - reader.pos:
                return None
            for _ in range(count):
                resource = reader.u8('resource')
                value = reader.number(kind, 'value')
                field = {0: 'hp', 7: 'hpMax'}.get(resource)
                if field is None:
                    continue
                if field in changes:
                    return None  # No precedence guess for duplicate health fields.
                changes[field] = value if 0 <= value <= MAX_HEALTH_VALUE else None
        if reader.pos != len(body) or not changes:
            return None
        return {'type': 'health', 'entityId': entity, 'changes': changes}
    except DecodeError:
        return None
