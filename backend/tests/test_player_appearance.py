"""Appearance snapshot regression fixtures contain no real captured identities."""
import copy
import json
import struct
import unittest
from unittest.mock import patch

from backend.player_appearance import (
    MAX_INT64, appearance_from_body, copy_appearance, empty_appearance,
    project_appearance,
)
from backend.player_protocol import decode_player_record
from backend.vendor.aion_player_appearance import decode_additional


def varint(value):
    result = bytearray()
    while value >= 128:
        result.append((value & 127) | 128)
        value >>= 7
    result.append(value)
    return bytes(result)


def fixture(hp=75, maximum=100, effects=2, guild='Test guild', rank=3,
            cp=141105, gs=2319, side=None, effect_ids=None, combat=None, movement=None,
            equip_layout=None, social=None):
    """Independent small native-layout writer with packet-wide packed bools."""
    out = bytearray()
    bool_offset, bool_bit = None, 8

    def boolean(value):
        nonlocal bool_offset, bool_bit
        if bool_bit == 8:
            bool_offset, bool_bit = len(out), 0
            out.append(0)
        out[bool_offset] |= int(value) << bool_bit
        bool_bit += 1

    outer = (2 if guild is not None else 0) | (1 << 24 if rank is not None else 0)
    if movement is not None:
        outer |= 1 << 2
    if social is not None:
        outer |= 1 << 20
    out.extend(b'!' + struct.pack('<I', outer) + bytes([0x17 if side is not None else 7]))
    out.extend(b'\x04Test' + struct.pack('<I', 22) + bytes([2, 1]))
    if side is not None:
        out.append(side)
    prefix_size = len(out)
    state_mask = 1 << 6 if combat is not None else 0
    out.extend(struct.pack('<HffffHB', state_mask, 1.5, -2.25, 30.0, 0.0, 0, 1))
    out.extend(varint(hp) + varint(maximum) + struct.pack('<13i', *([0] * 13)))
    if combat is not None:
        out.append(combat)
    if guild is not None:
        text = guild.encode('utf-8')
        out.extend(struct.pack('<q', 10) + varint(len(text)) + text)
        out.extend(struct.pack('<HBi qH', 0, 0, 0, 0, 0) + b'\x00')
    if effect_ids is not None:
        effects = len(effect_ids)
    out.extend(varint(effects))
    for index in range(effects):
        # Two instances of the SAME effect must still count as two.
        effect_id = 1000 if effect_ids is None else effect_ids[index]
        out.extend(b'\x10' + varint(index + 1) + struct.pack('<iqqB', effect_id, 1000, 99999, 1))
        boolean(False)
        out.extend(struct.pack('<fff', 1.5, -2.25, 30.0))
    count = 6 if equip_layout else 0
    out.extend(varint(count))
    for slot in range(1, count + 1):
        out.extend(struct.pack('<iBBq', 1000000 + slot, 15, slot, 0))
        boolean(False)
        out.extend(struct.pack('<iBB', 0, 0, 0))  # No skin, decorations or godstones.
        for value in (True, True, False):
            boolean(value)
        if equip_layout == 's2':
            boolean(False)
        out.extend(varint(14))
    if movement is not None:
        out.append(movement)
    out.extend(struct.pack('<q', 987654) + b'\x00')  # Character database ID, empty stats.
    out.extend(struct.pack('<iii', 45, 7, gs) + b'\x00')  # Levels, GS, empty customization.
    if social is not None:
        out.extend(struct.pack('<BBiBB', social, 1, 202, 1, 1))
        boolean(False)
        out.extend(struct.pack('<iqiq', 7, 1000, 10, 1001))
        if social & 8:
            out.extend(struct.pack('<i', 99))
    if rank is not None:
        out.extend(struct.pack('<i', rank))
    out.extend(struct.pack('<qB', cp, 0))
    boolean(False)
    return bytes(out), prefix_size


class AppearanceTests(unittest.TestCase):
    def test_equipment_layouts_preserve_card_and_shared_booleans(self):
        for layout in ('s1', 's2'):
            for effects in (0, 1, 5, 8, 11):
                with self.subTest(layout=layout, effects=effects):
                    body, _ = fixture(equip_layout=layout, effects=effects,
                                      cp=178232, gs=2890, movement=7)
                    result = decode_additional('45 36', body)
                    self.assertEqual(result['appearance_tail_status'], 'complete')
                    self.assertEqual(result['bytes_read'], len(body))
                    view = appearance_from_body(body)
                    self.assertEqual((view['cp'], view['gs'], view['pvpRankCode'],
                                      view['level'], view['movementCode']), (178232, 2890, 3, 45, 7))

    def test_s2_social_with_and_without_grade(self):
        for flags, rank in ((7, 17), (15, 19), (15, None)):
            with self.subTest(flags=flags, rank=rank):
                body, _ = fixture(equip_layout='s2', social=flags, rank=rank, side=1)
                row = decode_player_record('45 36', body)
                self.assertEqual(row['factionCode'], 1)
                view = row['appearance']
                self.assertEqual((view['cp'], view['gs'], view['pvpRankCode']), (141105, 2319, rank))

    def test_invalid_s2_keeps_presence_and_never_promotes_a_partial_tail(self):
        complete, _ = fixture(equip_layout='s2', social=15)
        unknown, _ = fixture(equip_layout='s2', social=31)
        for body in [unknown, complete + b'\xff', *(complete[:-n] for n in range(1, 56))]:
            row = decode_player_record('45 36', body)
            self.assertEqual((row['name'], row['appearance']['hp']), ('Test', '75'))
            for field in ('cp', 'gs', 'level', 'pvpRankCode'):
                self.assertIsNone(row['appearance'][field], (len(body), field))

    def test_only_exact_buff_types_count_and_unknown_withholds_total(self):
        types = {'1000': 'B', '1001': 'D', '1002': 'P', '1003': 'I'}
        with patch('backend.player_appearance._buff_types', return_value=types):
            body, _ = fixture(effect_ids=[1000, 1001, 1002, 1003, 1000])
            self.assertEqual(appearance_from_body(body)['buffCount'], 2)
            body, _ = fixture(effect_ids=[1001, 1002, 1003])
            self.assertEqual(appearance_from_body(body)['buffCount'], 0)
            body, _ = fixture(effect_ids=[1000, 999999999])
            event = decode_player_record('45 36', body)
            self.assertIsNone(event['appearance']['buffCount'])
            self.assertEqual(event['appearance']['cp'], 141105)
            self.assertEqual(event['name'], 'Test')

    def test_missing_or_changed_catalogue_does_not_break_other_details(self):
        from backend.player_appearance import _buff_types
        for error in (OSError('missing'), None):
            _buff_types.cache_clear()
            options = {'side_effect': error} if error else {'return_value': b'{}'}
            with patch('backend.player_appearance.Path.read_bytes', **options):
                event = decode_player_record('45 36', fixture()[0])
                self.assertIsNone(event['appearance']['buffCount'])
                self.assertEqual(event['appearance']['gs'], 2319)
                self.assertEqual(event['factionCode'], 2)
        _buff_types.cache_clear()

    def test_known_values_and_instance_count_from_one_message(self):
        body, _ = fixture()
        self.assertEqual(decode_additional('45 36', body)['appearance_tail_status'], 'complete')
        self.assertEqual(appearance_from_body(body), {
            'hp': '75', 'hpMax': '100', 'hpPercent': 75.0,
            'cp': 141105, 'gs': 2319, 'pvpRankCode': 3, 'buffCount': 2,
            'level': 45, 'conquerorLevel': 7, 'guildName': 'Test guild',
            'position': {'x': 1.5, 'y': -2.25, 'z': 30.0},
            'inCombat': None, 'movementCode': None,
        })

    def test_explicit_activity_states_keep_old_values_and_missing_unknown(self):
        baseline = appearance_from_body(fixture()[0])
        for combat, expected in ((None, None), (0, False), (1, True), (2, None), (255, None)):
            for movement in (None, 0, 1, 6, 7, 8, 255):
                with self.subTest(combat=combat, movement=movement):
                    view = appearance_from_body(fixture(combat=combat, movement=movement)[0])
                    self.assertIs(view['inCombat'], expected)
                    self.assertEqual(view['movementCode'], movement)
                    self.assertEqual({**view, 'inCombat': None, 'movementCode': None}, baseline)

    def test_activity_states_require_spans_masks_and_committed_stages(self):
        body, _ = fixture(combat=1, movement=8)
        original = decode_additional('45 36', body)
        for path, target in (
            ('appearance_state.combat_state_raw', 'inCombat'),
            ('appearance_tail.move_state_raw', 'movementCode'),
        ):
            for mutation in ('missing', 'outside', 'zero_length', 'wide', 'wrong_type', 'stage', 'mask'):
                with self.subTest(target=target, mutation=mutation):
                    decoded = copy.deepcopy(original)
                    if mutation == 'missing':
                        decoded['field_offsets'].pop(path)
                    elif mutation == 'outside':
                        decoded['field_offsets'][path]['offset'] = len(body)
                    elif mutation in ('zero_length', 'wide'):
                        decoded['field_offsets'][path]['length'] = 0 if mutation == 'zero_length' else 2
                    elif mutation == 'wrong_type':
                        decoded['field_wire_types'][path] = 'bool_bit'
                    elif mutation == 'stage':
                        decoded['appearance_state_status' if target == 'inCombat' else 'appearance_tail_status'] = 'partial'
                    elif target == 'inCombat':
                        decoded['fields']['appearance_state']['mask_raw'] &= ~(1 << 6)
                    else:
                        decoded['fields']['mask1_raw'] &= ~(1 << 2)
                    self.assertIsNone(project_appearance(decoded, len(body))[target])

    def test_activity_truncation_and_unsupported_mask_preserve_presence(self):
        body, prefix = fixture(side=1, combat=1, movement=8)
        parsed = decode_additional('45 36', body)
        combat_end = parsed['field_offsets']['appearance_state.combat_state_raw']['offset'] + 1
        for size in range(prefix, len(body)):
            event = decode_player_record('45 36', body[:size])
            self.assertEqual(event['factionCode'], 1)
            self.assertIsNone(event['appearance']['movementCode'])
            self.assertIs(event['appearance']['inCombat'], True if size >= combat_end else None)
        altered = bytearray(body)
        offset = parsed['field_offsets']['appearance_state.mask_raw']['offset']
        altered[offset] |= 1  # Unsupported local-coordinate state branch.
        view = decode_player_record('45 36', altered)['appearance']
        self.assertIsNone(view['inCombat'])
        self.assertIsNone(view['movementCode'])

    def test_legacy_shape_is_normalized_without_mutation_and_extras_rejected(self):
        view = appearance_from_body(fixture(combat=1, movement=7)[0])
        legacy = {key: value for key, value in view.items() if key not in ('inCombat', 'movementCode')}
        normalized = copy_appearance(legacy)
        self.assertIsNone(normalized['inCombat'])
        self.assertIsNone(normalized['movementCode'])
        self.assertEqual(len(legacy), 11)
        normalized['position']['x'] = 999
        self.assertEqual(legacy['position']['x'], 1.5)
        for invalid in ({**legacy, 'inCombat': True}, {**view, 'extra': None}):
            with self.assertRaises(ValueError):
                copy_appearance(invalid)

    def test_zero_effects_and_optional_absence_do_not_invent_values(self):
        body, _ = fixture(effects=0, guild=None, rank=None)
        view = appearance_from_body(body)
        self.assertEqual(view['buffCount'], 0)
        self.assertIsNone(view['guildName'])
        self.assertIsNone(view['pvpRankCode'])
        self.assertEqual(view['cp'], 141105)
        body, _ = fixture(guild='', rank=0)
        self.assertEqual(appearance_from_body(body)['guildName'], '')
        self.assertEqual(appearance_from_body(body)['pvpRankCode'], 0)

    def test_hp_strings_preserve_large_values_and_ratio_is_not_clamped(self):
        for number in (0, 2**53 + 1, MAX_INT64):
            body, _ = fixture(hp=number, maximum=100)
            view = appearance_from_body(body)
            self.assertEqual(view['hp'], str(number))
            self.assertEqual(json.loads(json.dumps(view))['hp'], str(number))
            self.assertEqual(view['hpPercent'], 100.0 * number / 100)
        body, _ = fixture(hp=150, maximum=100)
        self.assertEqual(appearance_from_body(body)['hpPercent'], 150.0)
        body, _ = fixture(maximum=0)
        self.assertIsNone(appearance_from_body(body)['hpPercent'])
        self.assertEqual(appearance_from_body(body)['hpMax'], '0')

    def test_invalid_hp_encoding_never_leaks_partial_pair(self):
        body, _ = fixture(hp=2**63)
        view = appearance_from_body(body)
        self.assertIsNone(view['hp'])
        self.assertIsNone(view['hpMax'])
        self.assertIsNone(view['cp'])

    def test_negative_tail_numbers_are_unknown_without_losing_identity(self):
        body, _ = fixture(cp=-1, gs=-1, rank=-1)
        event = decode_player_record('45 36', body)
        self.assertEqual(event['name'], 'Test')
        self.assertIsNone(event['appearance']['cp'])
        self.assertIsNone(event['appearance']['gs'])
        self.assertIsNone(event['appearance']['pvpRankCode'])
        self.assertEqual(event['appearance']['level'], 45)

    def test_all_tail_truncations_preserve_presence_but_withhold_tail_values(self):
        body, prefix_size = fixture(side=1)
        for size in range(prefix_size, len(body)):
            event = decode_player_record('45 36', body[:size])
            self.assertEqual((event['entityId'], event['name'], event['factionCode']), (33, 'Test', 1))
            for key in ('cp', 'gs', 'pvpRankCode', 'level', 'conquerorLevel'):
                self.assertIsNone(event['appearance'][key], (size, key))
        self.assertEqual(decode_player_record('45 36', body)['appearance']['cp'], 141105)

    def test_unknown_suffix_keeps_complete_effect_count_and_hp_only(self):
        body, _ = fixture()
        event = decode_player_record('45 36', body + b'\xff')
        self.assertEqual(event['appearance']['buffCount'], 2)
        self.assertEqual(event['appearance']['hp'], '75')
        self.assertIsNone(event['appearance']['cp'])

    def test_effect_count_requires_complete_list_matching_count_and_every_span(self):
        body, _ = fixture()
        original = decode_additional('45 36', body)
        for mutation in ('status', 'count', 'span', 'empty_entry'):
            decoded = copy.deepcopy(original)
            if mutation == 'status':
                decoded['initial_abnormals_status'] = 'partial'
            elif mutation == 'count':
                decoded['fields']['initial_abnormal_count_raw'] = 1
            elif mutation == 'span':
                decoded['field_offsets'].pop('initial_abnormals[1].abnormal_id_raw')
            else:
                decoded['fields']['initial_abnormals'][1] = {}
            self.assertIsNone(project_appearance(decoded, len(body))['buffCount'])
        many, _ = fixture(effects=128)
        self.assertEqual(appearance_from_body(many)['buffCount'], 128)
        too_many, _ = fixture(effects=129)
        self.assertIsNone(appearance_from_body(too_many)['buffCount'])

    def test_projection_requires_typed_bounded_spans_and_complete_tail(self):
        body, _ = fixture()
        original = decode_additional('45 36', body)
        for source, target in (
            ('appearance_state.hp_raw', 'hp'), ('appearance_tail.combat_power_raw', 'cp'),
            ('appearance_guild.guild_name', 'guildName'), ('appearance_state.position.y', 'position'),
        ):
            decoded = copy.deepcopy(original)
            decoded['field_offsets'][source]['offset'] = len(body) + 1
            self.assertIsNone(project_appearance(decoded, len(body))[target])
        decoded = copy.deepcopy(original)
        decoded['field_wire_types']['appearance_tail.item_level_raw'] = 'f32'
        self.assertIsNone(project_appearance(decoded, len(body))['gs'])
        decoded = copy.deepcopy(original)
        decoded['appearance_tail_status'] = 'partial'
        self.assertIsNone(project_appearance(decoded, len(body))['cp'])
        decoded['bytes_read'] = len(body) + 1
        self.assertEqual(project_appearance(decoded, len(body)), empty_appearance())

    def test_optional_reader_failure_does_not_break_valid_presence_or_side(self):
        body, _ = fixture(side=1)
        with patch('backend.player_appearance.appearance', side_effect=ValueError('unsupported tail')):
            event = decode_player_record('45 36', body)
        self.assertEqual(event['factionCode'], 1)
        self.assertEqual(event['nominalFactionCode'], 2)
        self.assertEqual(event['appearance'], empty_appearance())

    def test_local_shape_bounds_and_nested_copy(self):
        view = appearance_from_body(fixture()[0])
        clone = copy_appearance(view)
        clone['position']['x'] = 999.0
        self.assertEqual(view['position']['x'], 1.5)
        for key, invalid in (
            ('hp', '01'), ('hp', '-1'), ('hp', str(2**63)), ('hp', 1),
            ('cp', True), ('cp', 2**63), ('gs', 2**31), ('buffCount', 129),
            ('inCombat', 1), ('inCombat', 'false'), ('movementCode', True),
            ('movementCode', -1), ('movementCode', 256), ('movementCode', 8.0),
            ('hpPercent', float('nan')), ('hpPercent', -1),
            ('hpPercent', None), ('hpPercent', 74.0), ('hpMax', None),
            ('hpPercent', 10**400),
            ('guildName', 'é' * 128), ('position', {'x': 0, 'y': 0, 'z': float('inf')}),
        ):
            with self.assertRaises(ValueError, msg=key):
                copy_appearance({**view, key: invalid})
        for invalid in (
            {**empty_appearance(), 'hpPercent': 0.0},
            {**view, 'hpMax': '0'},
            {**view, 'position': {'x': 10**400, 'y': 0, 'z': 0}},
        ):
            with self.assertRaises(ValueError):
                copy_appearance(invalid)


if __name__ == '__main__':
    unittest.main()
