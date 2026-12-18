"""Small receipt-time appearance view over the pinned sequential 45 36 reader.

This module enriches an already validated identity. Unknown suffixes never
change presence, camp selection or audio, and no older snapshot is reused.
"""
from __future__ import annotations

import math
import re
import hashlib
import json
from functools import lru_cache
from pathlib import Path

try:
    from .vendor.aion_player_appearance import decode_additional as appearance
except ImportError:
    from vendor.aion_player_appearance import decode_additional as appearance

MAX_INT64 = (1 << 63) - 1
MAX_INT32 = (1 << 31) - 1
MAX_BUFFS = 128
BUFF_TYPES_SHA256 = '7213b0b569e8efbdad17257b424d8309c4ca8919ee62e1a00467c9aaf907f4ba'
LEGACY_FIELDS = (
    'hp', 'hpMax', 'hpPercent', 'cp', 'gs', 'pvpRankCode', 'buffCount',
    'level', 'conquerorLevel', 'guildName', 'position',
)
FIELDS = LEGACY_FIELDS + ('inCombat', 'movementCode')


def empty_appearance() -> dict:
    return dict.fromkeys(FIELDS)


@lru_cache(maxsize=1)
def _buff_types():
    """Pinned local effect IDs; missing/changed data leaves only counts unknown."""
    try:
        data = (Path(__file__).parent / 'data' / 'abnormal_types.json').read_bytes()
        if hashlib.sha256(data).hexdigest() != BUFF_TYPES_SHA256:
            return {}
        rows = json.loads(data)
        if not isinstance(rows, dict) or any(
            re.fullmatch(r'0|[1-9][0-9]{0,9}', key) is None
            or int(key) > 0xffffffff or value not in ('B', 'D', 'P', 'I', None)
            for key, value in rows.items()
        ):
            return {}
        return rows
    except (OSError, ValueError, TypeError):
        return {}


def _count_buffs(effects):
    """Only Buff instances; one unknown ID prevents claiming an exact total."""
    types = _buff_types()
    count = 0
    for effect in effects:
        identifier = effect.get('abnormal_id_raw')
        if type(identifier) is not int or not 0 <= identifier <= 0xffffffff:
            return None
        kind = types.get(str(identifier))
        if kind is None:
            return None
        count += kind == 'B'
    return count


def _finite_number(value):
    if type(value) not in (int, float):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def copy_appearance(value: dict) -> dict:
    """Validate the bounded local JSON shape and return an independent copy."""
    if not isinstance(value, dict) or set(value) not in (set(LEGACY_FIELDS), set(FIELDS)):
        raise ValueError('invalid appearance fields')
    value = {**empty_appearance(), **value}
    if value['inCombat'] is not None and type(value['inCombat']) is not bool:
        raise ValueError('invalid appearance combat state')
    for key in ('hp', 'hpMax'):
        number = value[key]
        if number is not None and (
            not isinstance(number, str)
            or re.fullmatch(r'0|[1-9][0-9]{0,18}', number) is None
            or int(number) > MAX_INT64
        ):
            raise ValueError('invalid appearance HP')
    for key, maximum in (
        ('cp', MAX_INT64), ('gs', MAX_INT32), ('pvpRankCode', MAX_INT32),
        ('buffCount', MAX_BUFFS), ('level', MAX_INT32), ('conquerorLevel', MAX_INT32),
        ('movementCode', 255),
    ):
        number = value[key]
        if number is not None and (type(number) is not int or not 0 <= number <= maximum):
            raise ValueError('invalid appearance number')
    percent = value['hpPercent']
    if percent is not None and (
        not _finite_number(percent) or percent < 0
    ):
        raise ValueError('invalid appearance ratio')
    hp, maximum = value['hp'], value['hpMax']
    if (hp is None) != (maximum is None):
        raise ValueError('incomplete appearance HP pair')
    if hp is None or int(maximum) == 0:
        if percent is not None:
            raise ValueError('appearance ratio requires a nonzero HP maximum')
    elif (percent is None
          or not math.isclose(percent, 100.0 * int(hp) / int(maximum),
                              rel_tol=1e-12, abs_tol=1e-9)):
        raise ValueError('appearance ratio does not match the same HP pair')
    guild = value['guildName']
    if guild is not None and (not isinstance(guild, str) or len(guild.encode('utf-8')) > 255):
        raise ValueError('invalid appearance guild')
    position = value['position']
    if position is not None and (
        not isinstance(position, dict) or set(position) != {'x', 'y', 'z'}
        or any(not _finite_number(number) for number in position.values())
    ):
        raise ValueError('invalid appearance position')
    return {**value, 'position': dict(position) if position is not None else None}


def appearance_from_body(body: bytes) -> dict:
    return appearance_and_server(body)[0]


def appearance_and_server(body: bytes) -> tuple[dict, int | None]:
    """Read the optional server from the same walk, outside the public card."""
    try:
        decoded = appearance('45 36', body)
        card = project_appearance(decoded, len(body))
        server = None
        if isinstance(decoded, dict) and decoded.get('appearance_state_status') == 'complete':
            value = decoded['fields'].get('appearance_server_id_raw')
            if type(value) is int and 0 < value <= 65535:
                server = value
        return card, server
    except (ValueError, KeyError, IndexError, TypeError):
        # Presence has already validated the identity and ABY-SIDE boundary.
        # A future or truncated attribute layout is not a failed player arrival.
        return empty_appearance(), None


def project_appearance(decoded: dict | None, body_length: int) -> dict:
    """Project only typed, bounded spans from one decoded appearance message."""
    output = empty_appearance()
    if not isinstance(decoded, dict):
        return output
    fields = decoded.get('fields')
    offsets = decoded.get('field_offsets')
    types = decoded.get('field_wire_types')
    consumed = decoded.get('bytes_read')
    if (
        not isinstance(fields, dict) or not isinstance(offsets, dict)
        or not isinstance(types, dict) or type(consumed) is not int
        or not 0 <= consumed <= body_length
    ):
        return output

    def valid_span(path, kind=None):
        span = offsets.get(path)
        return (
            isinstance(span, dict) and type(span.get('offset')) is int
            and type(span.get('length')) is int
            and 0 <= span['offset'] <= consumed and 0 <= span['length']
            and span['offset'] + span['length'] <= consumed
            and path in types and (kind is None or types[path] == kind)
        )

    def number(values, prefix, key, kind, maximum):
        value = values.get(key)
        return value if (
            type(value) is int and 0 <= value <= maximum
            and valid_span(prefix + '.' + key, kind)
            and (kind != 'u8' or offsets[prefix + '.' + key]['length'] == 1)
        ) else None

    state = fields.get('appearance_state', {})
    if isinstance(state, dict):
        state_mask = number(state, 'appearance_state', 'mask_raw', 'u16', 65535)
        if (decoded.get('appearance_state_status') == 'complete'
                and state_mask is not None and state_mask & (1 << 6)):
            combat = number(state, 'appearance_state', 'combat_state_raw', 'u8', 1)
            if combat is not None:
                output['inCombat'] = bool(combat)
        hp = number(state, 'appearance_state', 'hp_raw', 'varint_u64', MAX_INT64)
        maximum = number(state, 'appearance_state', 'hp_max_raw', 'varint_u64', MAX_INT64)
        if hp is None or maximum is None:
            hp, maximum = None, None
        output['hp'] = str(hp) if hp is not None else None
        output['hpMax'] = str(maximum) if maximum is not None else None
        if hp is not None and maximum is not None and maximum > 0:
            # The raw same-message ratio may exceed 100%; never clamp it.
            output['hpPercent'] = 100.0 * hp / maximum
        position = state.get('position')
        if (isinstance(position, dict) and set(position) == {'x', 'y', 'z'}
                and all(_finite_number(position[axis])
                        and valid_span('appearance_state.position.' + axis, 'f32') for axis in 'xyz')):
            output['position'] = dict(position)

    tail = fields.get('appearance_tail')
    if decoded.get('appearance_tail_status') == 'complete' and isinstance(tail, dict):
        outer = fields.get('mask1_raw')
        if (type(outer) is int and outer & (1 << 2)
                and valid_span('mask1_raw', 'u32')):
            output['movementCode'] = number(tail, 'appearance_tail', 'move_state_raw', 'u8', 255)
        for target, source, kind, maximum in (
            ('cp', 'combat_power_raw', 'i64', MAX_INT64),
            ('gs', 'item_level_raw', 'i32', MAX_INT32),
            ('pvpRankCode', 'abyss_ranking_grade_raw', 'i32', MAX_INT32),
            ('level', 'level_raw', 'i32', MAX_INT32),
            ('conquerorLevel', 'conqueror_level_raw', 'i32', MAX_INT32),
        ):
            output[target] = number(tail, 'appearance_tail', source, kind, maximum)

    guild = fields.get('appearance_guild')
    if isinstance(guild, dict):
        name = guild.get('guild_name')
        if (isinstance(name, str) and len(name.encode('utf-8')) <= 255
                and valid_span('appearance_guild.guild_name', 'utf8')):
            output['guildName'] = name

    effects = fields.get('initial_abnormals')
    count = fields.get('initial_abnormal_count_raw')

    def leaves(value, path):
        if isinstance(value, dict):
            for key, child in value.items():
                yield from leaves(child, path + '.' + key)
        elif isinstance(value, list):
            for index, child in enumerate(value):
                yield from leaves(child, f'{path}[{index}]')
        else:
            yield path

    if (decoded.get('initial_abnormals_status') == 'complete'
            and type(count) is int and 0 <= count <= MAX_BUFFS
            and isinstance(effects, list) and len(effects) == count
            and valid_span('initial_abnormal_count_raw', 'varint_u32')
            and all(isinstance(effect, dict) and effect for effect in effects)):
        paths = list(leaves(effects, 'initial_abnormals'))
        if (not effects or paths) and all(valid_span(path) for path in paths):
            output['buffCount'] = _count_buffs(effects)
    return copy_appearance(output)
