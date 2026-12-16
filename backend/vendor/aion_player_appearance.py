"""Bounded sequential 45 36 player appearance reader, never a tail scanner.

Source layouts are pinned A2Core native writers and their typed mapping, with
independent community readers and local captures. Unsupported optional branches
stop at their boundary; the original identity prefix remains available.
"""
from __future__ import annotations

try:
    from .aion_effects import _Reader, DecodeError
    from .aion_identity_extensions import decode_additional as identity
except ImportError:
    from aion_effects import _Reader, DecodeError
    from aion_identity_extensions import decode_additional as identity

PIN = '2b5f72c141da5f123fafa9734750bbab57a11929'
SOURCE = f'https://github.com/Addiboii/A2Core/blob/{PIN}/server/Aion.Protocol/Native/PlayerPackets.cs'
QUESTLOG_SOURCE = 'references/player_appearance_2026-12-09/questlog_functions.json'
STATE_SUPPORTED = 0xD6C8
ABNORMAL_FLAGS_SUPPORTED = {0x10, 0x11, 0x13}
RESOURCE_NAMES = ('mp', 'mp_max', 'ap', 'ap_max', 'sp', 'sp_max', 'dp', 'dp_max',
                  'dp_step', 'op', 'op_max', 'fp', 'fp_max')


class _Stop(ValueError):
    pass


class _Cursor(_Reader):
    def __init__(self, data, offsets, types, position):
        super().__init__(data)
        self.pos, self.offsets, self.types = position, offsets, types
        self.bool_offset, self.bool_index = 0, 8

    def scalar(self, path, kind):
        start, bool_offset, bool_index = self.pos, self.bool_offset, self.bool_index
        try:
            return self._scalar(path, kind)
        except DecodeError:
            self.pos, self.bool_offset, self.bool_index = start, bool_offset, bool_index
            self.offsets.pop(path, None)
            self.types.pop(path, None)
            raise

    def _scalar(self, path, kind):
        if kind == 'varint_u32':
            value = self.varint(path)
        elif kind == 'varint_u64':
            start, value = self.pos, 0
            for i in range(10):
                byte = self.take(1, path)[0]
                if i == 9 and byte > 1:
                    raise DecodeError(path + ': uint64 overflow')
                value |= (byte & 127) << (7 * i)
                if not byte & 128:
                    if i and byte == 0:
                        raise DecodeError(path + ': nonminimal uint64')
                    break
            else:
                raise DecodeError(path + ': unterminated uint64')
            if value > 0x7FFFFFFFFFFFFFFF:
                raise DecodeError(path + ': negative signed HP sentinel unsupported')
            self.offsets[path] = {'offset': start, 'length': self.pos - start}
        elif kind == 'bool_bit':
            if self.bool_index == 8:
                self.bool_offset = self.pos
                self.take(1, path)
                self.bool_index = 0
            self.offsets[path] = {'offset': self.bool_offset, 'length': 1,
                                  'bit_index': self.bool_index}
            value = bool(self.data[self.bool_offset] & (1 << self.bool_index))
            self.bool_index += 1
        else:
            value = self.number({'u8': 'B', 'u16': 'H', 'u32': 'I', 'i32': 'i',
                                 'i64': 'q', 'u64': 'Q', 'f32': 'f'}[kind], path)
        self.types[path] = kind
        return value

    def vec(self, path):
        start = self.pos
        try:
            return {axis: self.scalar(path + '.' + axis, 'f32') for axis in 'xyz'}
        except DecodeError:
            self.pos = start
            for axis in 'xyz':
                self.offsets.pop(path + '.' + axis, None)
                self.types.pop(path + '.' + axis, None)
            raise

    def count(self, path, maximum):
        start = self.pos
        value = self.scalar(path, 'varint_u32')
        if value > maximum or value > len(self.data) - self.pos + 1:
            self.pos = start
            self.offsets.pop(path, None)
            self.types.pop(path, None)
            raise _Stop(path + ': count exceeds supported bound')
        return value

    def text(self, path):
        size = self.count(path + '_byte_length', 255)
        value = self.take(size, path).decode('utf-8', errors='strict')
        self.types[path] = 'utf8'
        return value

    def checkpoint(self):
        return self.pos, self.offsets.copy(), self.types.copy(), self.bool_offset, self.bool_index

    def restore(self, saved):
        self.pos, offsets, types, self.bool_offset, self.bool_index = saved
        self.offsets.clear(); self.offsets.update(offsets)
        self.types.clear(); self.types.update(types)


def _guild(r, path):
    out = {}
    for name, kind in (('guild_id_raw', 'i64'), ('guild_name', 'utf8'),
                       ('emblem_id_raw', 'u16'), ('member_grade_raw', 'u8'),
                       ('ranking_raw', 'i32'), ('union_id_raw', 'i64'),
                       ('union_emblem_id_raw', 'u16'), ('union_name', 'utf8')):
        key = path + '.' + name
        out[name] = r.text(key) if kind == 'utf8' else r.scalar(key, kind)
        if kind == 'utf8':
            out[name + '_byte_length'] = len(out[name].encode('utf-8'))
    return out


def _abnormal(r, path):
    a = {'flags_raw': r.scalar(path + '.flags_raw', 'u8')}
    # Other source-described branches, notably multiplier fields, have no
    # local appearance evidence yet. Preserve their complete entry as raw.
    if a['flags_raw'] not in ABNORMAL_FLAGS_SUPPORTED:
        raise _Stop('unsupported initial abnormal flags')
    for name, kind in (('buff_instance_id_raw', 'varint_u32'), ('abnormal_id_raw', 'i32'),
                       ('duration_ms_raw', 'i64'), ('end_server_epoch_ms_raw', 'i64')):
        a[name] = r.scalar(path + '.' + name, kind)
    if a['duration_ms_raw'] < -1:
        raise _Stop('initial abnormal duration below permanent sentinel')
    if a['flags_raw'] & 1:
        a['caster_entity_id_raw'] = r.scalar(path + '.caster_entity_id_raw', 'varint_u32')
    a['level_raw'] = r.scalar(path + '.level_raw', 'u8')
    if a['flags_raw'] & 2:
        a['skill_id_raw'] = r.scalar(path + '.skill_id_raw', 'i32')
    a['ready_to_remove_raw'] = r.scalar(path + '.ready_to_remove_raw', 'bool_bit')
    if a['flags_raw'] & 4:
        a['multiply_caster_entity_id_raw'] = r.scalar(path + '.multiply_caster_entity_id_raw', 'varint_u32')
    if a['flags_raw'] & 8:
        a['multiply_value_raw'] = r.scalar(path + '.multiply_value_raw', 'i32')
    if a['flags_raw'] & 16:
        a['range_base'] = r.vec(path + '.range_base')
    return a


def _equip(r, path, *, s2):
    e = {}
    for name, kind in (('item_id_raw', 'i32'), ('enchant_level_raw', 'u8'),
                       ('visual_slot_raw', 'u8'), ('period_expire_time_raw', 'i64'),
                       ('period_expired_raw', 'bool_bit'), ('skin_id_raw', 'i32')):
        e[name] = r.scalar(path + '.' + name, kind)
    e['deco_count_raw'] = r.count(path + '.deco_count_raw', 128)
    e['deco_slots'] = []
    for i in range(e['deco_count_raw']):
        p = f'{path}.deco_slots[{i}]'
        slot = {}
        for name, kind in (('slot_raw', 'u8'), ('color_r_raw', 'u8'), ('color_g_raw', 'u8'),
                           ('color_b_raw', 'u8'), ('color_remove_raw', 'bool_bit'),
                           ('material_id_raw', 'i32'), ('pattern_id_raw', 'i32'),
                           ('pattern_color_r_raw', 'u8'), ('pattern_color_g_raw', 'u8'),
                           ('pattern_color_b_raw', 'u8'), ('pattern_color_remove_raw', 'bool_bit'),
                           ('pattern_color_opacity_raw', 'u16'), ('pattern_opacity_raw', 'u16'),
                           ('pattern_size_horizontal_raw', 'u16'), ('pattern_size_vertical_raw', 'u16'),
                           ('pattern_type_raw', 'u8'), ('pattern_additional_raw', 'bool_bit'),
                           ('pattern_glossy_raw', 'u16'), ('pattern_metallic_raw', 'u16')):
            slot[name] = r.scalar(p + '.' + name, kind)
        e['deco_slots'].append(slot)
    e['godstone_count_raw'] = r.count(path + '.godstone_count_raw', 128)
    e['godstones_raw'] = [r.scalar(f'{path}.godstones_raw[{i}]', 'i32')
                          for i in range(e['godstone_count_raw'])]
    for name in ('display_raw', 'default_mesh_raw', 'override_raw'):
        e[name] = r.scalar(path + '.' + name, 'bool_bit')
    if s2:
        # The extra packed flag shares the cursor with every preceding effect.
        # Its meaning is unknown. It is not a standalone byte.
        e['unknown_flag_raw'] = r.scalar(path + '.unknown_flag_raw', 'bool_bit')
    e['fx_bits_raw'] = r.scalar(path + '.fx_bits_raw', 'varint_u32')
    return e


def _social(r):
    # PcSocialAction (Questlog zo). Only the two layouts observed on Global.
    path = 'appearance_tail.social.'
    flags = r.scalar(path + 'flags_raw', 'u8')
    if flags not in (7, 15):
        raise _Stop('unsupported social action mask')
    fields = {'flags_raw': flags}
    for name, kind in (('key_raw', 'u8'), ('id_raw', 'i32'), ('role_raw', 'u8'),
                       ('state_raw', 'u8'), ('only_chat_raw', 'bool_bit'), ('target_raw', 'i32'),
                       ('start_raw', 'i64'), ('leader_raw', 'i32'), ('leader_start_raw', 'i64')):
        fields[name] = r.scalar(path + name, kind)
    if flags & 8:
        fields['environment_key_raw'] = r.scalar(path + 'environment_key_raw', 'i32')
    return fields


def _distinct_slots(result):
    equips = result['fields']['appearance_equips']
    return len({e['visual_slot_raw'] for e in equips}) == len(equips)


def decode_additional(opcode, body):
    first = _decode_layout(opcode, body, s2=False)
    if not first or not first.get('fields', {}).get('appearance_equip_count_raw'):
        return first
    # A shifted bool cursor can occasionally reach EOF with duplicate slots.
    # Prefer the original layout unless a second, complete walk resolves it.
    if first.get('appearance_tail_status') == 'complete' and _distinct_slots(first):
        return first
    second = _decode_layout(opcode, body, s2=True)
    if second.get('appearance_tail_status') == 'complete' and _distinct_slots(second):
        return second
    return first


def _decode_layout(opcode, body, *, s2):
    try:
        op = bytes.fromhex(opcode).hex(' ').upper()
    except (TypeError, ValueError):
        return None
    if op != '45 36':
        return None
    result = identity(op, body)
    if result.get('identity_extension_status') != 'interpreted_prefix':
        return result
    f = result['fields']
    result['appearance_state_status'] = 'not_reached'
    result['initial_abnormals_status'] = 'not_reached'
    result['appearance_tail_status'] = 'not_reached'
    result['appearance_documentation'] = {
        'source': SOURCE, 'commit': PIN, 'checked_on': '2026-12-09',
        'corroborating_source': QUESTLOG_SOURCE,
        'schema_status': 'sequential_layout_correlated_with_local_captures',
        'wire_overrides': ['Guild emblem widths are u16, contrary to A2Core writer i32.',
                           'HP uses bounded nonnegative ULEB64, not the native writer uint32 limit.',
                           'Dyes and optional end fields follow the independently extracted Questlog reader.'],
        'rule': 'PLAYER-APPEAR-01',
        'limits': ['Received appearance snapshot, not continuously current actor state.',
                   'No automatic hostility, current range, buff-name or item-name inference.',
                   'An absent optional field is not an observed zero.',
                   'Rank labels require a separate validated catalogue.',
                   'Partial stages do not certify later fields.'],
    }
    types = {}
    for key in result['field_offsets']:
        types[key] = ('utf8' if key == 'character_name' else
                      'varint_u32' if key == 'entity_id_raw' else
                      'u32' if key in ('mask1_raw', 'class_code_raw') else 'u8')
    result['field_wire_types'] = types
    name_length_offset = result['field_offsets']['character_name_byte_length']['offset']
    f['character_name_byte_length'] = bytes(body)[name_length_offset]
    r = _Cursor(bytes(body), result['field_offsets'], types, result['bytes_read'])
    stage = 'prefix'
    try:
        if not 0 < f['character_name_byte_length'] < 128:
            raise _Stop('only short nonempty character names validated')
        if f['mask2_raw'] == 0x17:
            f['appearance_post_gender_raw'] = r.scalar('appearance_post_gender_raw', 'u8')
        stage = 'state'
        result['appearance_state_status'] = 'partial'
        s = f['appearance_state'] = {}
        s['mask_raw'] = r.scalar('appearance_state.mask_raw', 'u16')
        mask = s['mask_raw']
        if mask & ~STATE_SUPPORTED:
            raise _Stop('unsupported CharState optional mask')
        s['position'] = r.vec('appearance_state.position')
        s['direction_raw'] = r.scalar('appearance_state.direction_raw', 'f32')
        s['move_direction_raw'] = r.scalar('appearance_state.move_direction_raw', 'u16')
        if mask & 8:
            s['velocity'] = r.vec('appearance_state.velocity')
        s['live_raw'] = r.scalar('appearance_state.live_raw', 'u8')
        # HP pair is committed atomically, never a percentage from a partial pair.
        checkpoint = r.checkpoint()
        try:
            hp = r.scalar('appearance_state.hp_raw', 'varint_u64')
            hp_max = r.scalar('appearance_state.hp_max_raw', 'varint_u64')
        except (DecodeError, _Stop):
            r.restore(checkpoint)
            raise
        s.update(hp_raw=hp, hp_max_raw=hp_max)
        s['resources'] = resources = {}
        for name in RESOURCE_NAMES:
            resources[name + '_raw'] = r.scalar('appearance_state.resources.' + name + '_raw', 'i32')
        for bit, name, kind in ((6, 'combat_state_raw', 'u8'), (7, 'toggle_flags_raw', 'i32'),
                                (9, 'relationship_raw', 'u8'), (10, 'lockon_target_raw', 'varint_u32'),
                                (12, 'wing_id_raw', 'i32'), (14, 'wing_skin_id_raw', 'i32'),
                                (15, 'title_id_raw', 'i32')):
            if mask & (1 << bit):
                s[name] = r.scalar('appearance_state.' + name, kind)
        result['appearance_state_status'] = 'complete'
        stage = 'guild'
        outer = f['mask1_raw']
        if outer & 1:
            f['appearance_server_id_raw'] = r.scalar('appearance_server_id_raw', 'u16')
        if outer & 2:
            checkpoint = r.checkpoint()
            try:
                f['appearance_guild'] = _guild(r, 'appearance_guild')
            except (DecodeError, _Stop, UnicodeError):
                r.restore(checkpoint)
                raise
        stage = 'abnormals'
        result['initial_abnormals_status'] = 'partial'
        f['initial_abnormal_count_raw'] = r.count('initial_abnormal_count_raw', 128)
        f['initial_abnormals'] = []
        for i in range(f['initial_abnormal_count_raw']):
            checkpoint = r.checkpoint()
            try:
                entry = _abnormal(r, f'initial_abnormals[{i}]')
            except (DecodeError, _Stop):
                r.restore(checkpoint)
                raise
            f['initial_abnormals'].append(entry)
        result['initial_abnormals_status'] = 'complete'
        stage = 'equips'
        f['appearance_equip_count_raw'] = r.count('appearance_equip_count_raw', 32)
        f['appearance_equips'] = []
        for i in range(f['appearance_equip_count_raw']):
            checkpoint = r.checkpoint()
            try:
                entry = _equip(r, f'appearance_equips[{i}]', s2=s2)
            except (DecodeError, _Stop):
                r.restore(checkpoint)
                raise
            f['appearance_equips'].append(entry)
        stage = 'tail'
        tail_boundary = r.pos
        result['appearance_tail_status'] = 'partial'
        tail = f['appearance_tail'] = {}
        for bit, name, kind in ((2, 'move_state_raw', 'u8'), (3, 'move_substate_raw', 'u8'),
                                (4, 'sprinting_raw', 'bool_bit')):
            if outer & (1 << bit):
                tail[name] = r.scalar('appearance_tail.' + name, kind)
        if outer & 0xFE0:
            raise _Stop('unsupported rest/glide/parkour/wind appearance branch')
        if outer & (1 << 12):
            tail['dead_reckoning_raw'] = r.scalar('appearance_tail.dead_reckoning_raw', 'bool_bit')
        if outer & (1 << 13):
            tail['reason_raw'] = r.scalar('appearance_tail.reason_raw', 'u8')
        if outer & (1 << 14):
            raise _Stop('unsupported aggressive appearance branch')
        tail['character_dbid_raw'] = r.scalar('appearance_tail.character_dbid_raw', 'i64')
        tail['stat_count_raw'] = r.count('appearance_tail.stat_count_raw', 128)
        tail['stats'] = []
        for i in range(tail['stat_count_raw']):
            path = f'appearance_tail.stats[{i}]'
            tail['stats'].append({'stat_id_raw': r.scalar(path + '.stat_id_raw', 'u16'),
                                  'value_raw': r.scalar(path + '.value_raw', 'i32')})
        for name in ('level_raw', 'conqueror_level_raw', 'item_level_raw'):
            tail[name] = r.scalar('appearance_tail.' + name, 'i32')
        for bit, name in ((15, 'ride_data_id_raw'), (16, 'vessel_key_raw'), (17, 'teleport_effect_raw')):
            if outer & (1 << bit):
                tail[name] = r.scalar('appearance_tail.' + name, 'i32')
        count = r.count('appearance_tail.customizing_byte_count_raw', 65535)
        tail['customizing_byte_count_raw'] = count
        tail['customizing_hex'] = r.take(count, 'appearance_tail.customizing_hex').hex()
        types['appearance_tail.customizing_hex'] = 'bytes_hex'
        if outer & (1 << 18):
            tail['voice_type_raw'] = r.scalar('appearance_tail.voice_type_raw', 'u8')
        if outer & (1 << 19) or (not s2 and outer & (1 << 20)):
            raise _Stop('unsupported airspace/social appearance branch')
        if outer & (1 << 20):
            tail['social'] = _social(r)
        for bit, name in ((21, 'sealstone_item_id_raw'), (22, 'mimic_npc_data_id_raw'),
                          (23, 'default_ride_data_id_raw'), (24, 'abyss_ranking_grade_raw')):
            if outer & (1 << bit):
                tail[name] = r.scalar('appearance_tail.' + name, 'i32')
        if outer & (1 << 25):
            tail['rift_pvp_raw'] = r.scalar('appearance_tail.rift_pvp_raw', 'bool_bit')
        if outer & (1 << 26):
            tail['polymorph_abnormal_uid_raw'] = r.scalar('appearance_tail.polymorph_abnormal_uid_raw', 'i32')
        if outer & ~0x07FFFFFF:
            raise _Stop('unsupported higher appearance mask bits')
        tail['combat_power_raw'] = r.scalar('appearance_tail.combat_power_raw', 'i64')
        tail['die_type_raw'] = r.scalar('appearance_tail.die_type_raw', 'u8')
        tail['peace_show_weapon_raw'] = r.scalar('appearance_tail.peace_show_weapon_raw', 'bool_bit')
        if r.pos != len(r.data):
            raise _Stop('unexpected suffix after appearance tail')
        if s2:
            result['appearance_documentation'].update(
                checked_on='2026-12-16', local_extension='PLAYER-CARD-01/S2')
        result['appearance_tail_status'] = 'complete'
        result['decode_status'] = 'decoded'
        result['partial_reason'] = None
    except (DecodeError, _Stop, UnicodeError) as exc:
        # Tail numeric fields require the complete suffix alignment. Retain them
        # separately as candidates, never promote CP/GS/rank from a failed walk.
        if stage == 'tail' and 'appearance_tail' in f:
            candidate = f.pop('appearance_tail')
            result['appearance_tail_candidate'] = candidate
            result['appearance_tail_candidate_offsets'] = {
                k: v for k, v in r.offsets.items() if k.startswith('appearance_tail.')}
            result['appearance_tail_candidate_types'] = {
                k: v for k, v in types.items() if k.startswith('appearance_tail.')}
            # A bool may reuse an earlier byte: rewind to saved stage boundary.
            r.pos = tail_boundary
            for key in list(r.offsets):
                if key.startswith('appearance_tail.'):
                    del r.offsets[key]; types.pop(key, None)
        result['appearance_stop_stage'] = stage
        result['appearance_error'] = str(exc)
        result['decode_status'] = 'partial'
        result['partial_reason'] = str(exc)
    result['bytes_read'] = r.pos
    result['trailing_hex'] = r.data[r.pos:].hex()
    return result
