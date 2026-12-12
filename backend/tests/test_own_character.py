"""OWN-STATE-01: attribution, lifecycle, LOC-01 and unchanged contact output."""
import hashlib
import math
from pathlib import Path
import struct
import sys
import unittest
from unittest.mock import patch

from backend.own_character import OwnCharacterObservations
from backend.player_protocol import decode_player_record
from backend.player_roster import Roster
from backend.tests.test_player_protocol import identity as contact_identity

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radar_service import RadarService


def varint(value):
    out = bytearray()
    while value >= 128:
        out.append((value & 127) | 128)
        value >>= 7
    out.append(value)
    return bytes(out)


def own_identity(entity=12627, name='OwnHero', faction=2, code=31, mask=0x3f):
    encoded = name.encode('utf8')
    return (varint(entity) + struct.pack('<IBB', 0, mask, len(encoded)) + encoded
            + struct.pack('<HIBI', 2301, code, faction, 50))


def target(map_id=20):
    return struct.pack('<iiqffffBBqBBBB', 1, map_id, 300, 10, 20, 30, 45,
                       0, 0, 0, 0, 70, 0, 0)


def environment(opcode, map_id=20, entering=1):
    return (struct.pack('<iBqBB', map_id, 0, 0, entering, 0)
            if opcode == '01 40' else struct.pack('<iBB', map_id, 0, entering))


def buff(caster=12627, recipient=99, opcode='2A 38', position=(1, 2, 3)):
    return (varint(recipient) + (b'\x01' if opcode == '2A 38' else b'')
            + b'\x11' + varint(3) + struct.pack('<Iqq', 100, 5000, 100000)
            + varint(caster) + b'\x01\x00' + struct.pack('<fff', *position))


def contact(entity=7):
    return {'type': 'upsert', 'entityId': entity, 'name': 'Contact',
            'factionCode': 1, 'classCode': 22, 'classKey': 'elementalist'}


# Six real byte layouts; only these movement variants are newly consumed here.
MOVEMENTS = (
    ('1E 37', 'd3621102d231ad458bc923c610d11e475de400000000000000000000000001',
     (5542.2275390625, -10482.3857421875, 40657.0625)),
    ('1E 37', 'd3621102d231ad458bc923c610e91a475de400000000000000000000000001',
     (5542.2275390625, -10482.3857421875, 39657.0625)),
    ('1E 37', 'd362110254da45c73da3f7c6de4f0847f4e600000000000000000000000001',
     (-50650.328125, -31697.619140625, 34895.8671875)),
    ('1E 37', 'd3621102206829c790caeac69adbed460e2200000000000000000000000001',
     (-43368.125, -30053.28125, 30445.80078125)),
    ('1A 37', 'd362000756b026c77dcfe4c6df339fc5921c',
     (-42672.3359375, -29287.744140625, -5094.48388671875)),
    ('1A 37', 'd362000711380bc7eefce9c6272403475eb3',
     (-35640.06640625, -29950.46484375, 33572.15234375)),
)


class OwnCharacterTests(unittest.TestCase):
    def setUp(self):
        self.roster = Roster()
        self.time = 100.0

    def record(self, opcode, body, flow='a', timestamp=None):
        event = decode_player_record(opcode, body)
        if event is not None:
            self.roster.apply(flow, event)
        self.time += 1
        return self.roster.observe_own_record(
            flow, opcode, body, self.time if timestamp is None else timestamp, event)

    def own(self, flow='a'):
        return next(state for state in self.roster.own_snapshot() if state['flowId'] == flow)

    def enter(self, map_id=20, flow='a', entity=12627):
        self.record('21 36', target(map_id), flow)
        self.record('33 36', own_identity(entity=entity), flow)
        self.record('01 40', environment('01 40', map_id), flow)
        self.record('02 40', environment('02 40', map_id), flow)

    def test_identity_keeps_nominal_race_and_source_without_abyss_side_guess(self):
        raw = own_identity(name='Пример', faction=2)
        self.record('33 36', raw)
        actual = self.own()['identity']
        self.assertEqual((actual['entityId'], actual['name'], actual['nominalFactionCode']),
                         (12627, 'Пример', 2))
        self.assertEqual((actual['classCode'], actual['classKey'], actual['level']),
                         (31, 'cleric', 50))
        self.assertIsNone(actual['effectiveFactionCode'])
        self.assertEqual(actual['source']['bodySha256'], hashlib.sha256(raw).hexdigest())
        self.assertEqual(actual['source']['direction'], 'S2C')
        span = actual['source']['fieldOffsets']['faction_code_raw']
        self.assertEqual(raw[span['offset']:span['offset'] + span['length']], b'\x02')
        self.assertEqual(self.roster.snapshot(), [])
        self.assertIsNone(self.own()['lastPosition'])

    def test_target_never_becomes_position_or_current_map(self):
        self.record('21 36', target())
        state = self.own()
        self.assertEqual(state['targetLocation']['mapId'], 20)
        self.assertIsNone(state['identity'])
        self.assertIsNone(state['lastPosition'])
        self.assertIsNone(state['currentLocation'])
        self.record('33 36', own_identity())
        self.assertIsNone(self.own()['lastPosition'])
        self.assertIsNone(self.own()['currentLocation'])

    def test_loc01_requires_all_four_ordered_sources(self):
        self.enter()
        current = self.own()['currentLocation']
        self.assertEqual(current['mapId'], 20)
        self.assertEqual(current['confirmationKind'], 'server_environment_entered')
        self.assertEqual(current['ruleId'], 'LOC-01')
        sources = current['evidence']
        self.assertEqual([sources[key]['opcode'] for key in sources],
                         ['21 36', '33 36', '01 40', '02 40'])
        sequences = [source['sequence'] for source in sources.values()]
        self.assertEqual(sequences, sorted(set(sequences)))
        self.assertEqual(current['receivedAt'], self.time)

    def test_equal_receive_times_still_require_callback_order(self):
        for opcode, raw in (('21 36', target()), ('33 36', own_identity()),
                            ('01 40', environment('01 40')),
                            ('02 40', environment('02 40'))):
            self.record(opcode, raw, timestamp=123.0)
        self.assertEqual(self.own()['currentLocation']['receivedAt'], 123.0)

    def test_wrong_order_missing_own_mismatch_and_nonenter_do_not_confirm(self):
        cases = (
            [('21 36', target()), ('01 40', environment('01 40')),
             ('33 36', own_identity()), ('02 40', environment('02 40'))],
            [('21 36', target()), ('33 36', own_identity()),
             ('02 40', environment('02 40')), ('01 40', environment('01 40'))],
            [('21 36', target()), ('33 36', own_identity()),
             ('01 40', environment('01 40', map_id=1110)),
             ('02 40', environment('02 40'))],
            [('21 36', target()), ('33 36', own_identity()),
             ('01 40', environment('01 40', entering=0)),
             ('02 40', environment('02 40'))],
        )
        for records in cases:
            with self.subTest(records=records):
                self.roster.clear()
                for opcode, raw in records:
                    self.record(opcode, raw)
                self.assertIsNone(self.own()['currentLocation'])
                self.record('01 40', environment('01 40'))
                self.record('02 40', environment('02 40'))
                self.assertIsNone(self.own()['currentLocation'])
                self.enter()
                self.assertEqual(self.own()['currentLocation']['mapId'], 20)

    def test_partial_or_mismatched_environment_invalidates_current_only(self):
        for opcode, raw in (('01 40', environment('01 40', 1110)),
                            ('02 40', environment('02 40') + b'\0'),
                            ('01 40', b'\x01'),
                            ('01 40', environment('01 40')[:-1] + b'\x01')):
            with self.subTest(opcode=opcode, raw=raw):
                self.roster.clear()
                self.enter()
                self.roster.apply('a', contact())
                before = self.roster.snapshot()
                self.record(opcode, raw)
                self.assertIsNone(self.own()['currentLocation'])
                self.assertEqual(self.roster.snapshot(), before)
                self.assertEqual(self.own()['identity']['entityId'], 12627)

    def test_nonentry_environment_update_keeps_confirmed_context(self):
        self.enter()
        before = self.own()['currentLocation']
        self.record('01 40', environment('01 40', entering=0))
        self.assertEqual(self.own()['currentLocation'], before)

    def test_buff_position_belongs_to_caster_and_requires_existing_own_binding(self):
        self.record('2A 38', buff())
        self.assertEqual(self.roster.own_snapshot(), [])
        self.record('33 36', own_identity())
        self.record('2A 38', buff(caster=99, recipient=12627))
        self.assertIsNone(self.own()['lastPosition'])
        self.record('2A 38', buff(caster=12627, recipient=99))
        first = self.own()['lastPosition']
        self.assertEqual(first['entityId'], 12627)
        self.assertEqual(first['observationKind'], 'buff_caster')
        self.assertEqual(first['coordinates']['x'], 1.0)
        self.assertIsNone(first['mapId'])
        self.record('2B 38', buff(opcode='2B 38', position=(4, 5, 6)))
        self.assertEqual(self.own()['lastPosition']['coordinates']['z'], 6.0)
        self.assertEqual(self.own()['positionObservationCount'], 2)

    def test_all_six_raw_stop_fall_positions_and_spans(self):
        self.enter()
        for index, (opcode, body_hex, expected) in enumerate(MOVEMENTS):
            with self.subTest(index=index):
                raw = bytes.fromhex(body_hex)
                self.record(opcode, raw)
                result = self.own()['lastPosition']
                self.assertEqual(tuple(result['coordinates'][a] for a in 'xyz'), expected)
                self.assertEqual(result['mapId'], 20)
                self.assertEqual(result['source']['opcode'], opcode)
                for axis, value in zip('xyz', expected):
                    span = result['source']['fieldOffsets']['position.' + axis]
                    self.assertEqual(span['length'], 4)
                    self.assertEqual(struct.unpack_from('<f', raw, span['offset'])[0], value)
        self.assertEqual(self.own()['positionObservationCount'], 6)

    def test_malformed_movements_and_unknown_masks_preserve_last_known_observation(self):
        self.record('33 36', own_identity())
        self.record('2A 38', buff())
        before = self.own()['lastPosition']
        for opcode, body_hex, _ in MOVEMENTS[::4]:
            raw = bytes.fromhex(body_hex)
            mutations = [raw[:end] for end in range(len(raw))] + [raw + b'\0']
            unknown = bytearray(raw)
            unknown[2] = 0xff
            mutations.append(bytes(unknown))
            nonfinite = bytearray(raw)
            nonfinite[4:8] = struct.pack('<f', math.nan)
            mutations.append(bytes(nonfinite))
            for bad in mutations:
                self.record(opcode, bad)
                self.assertEqual(self.own()['lastPosition'], before)
        self.assertEqual(self.own()['positionObservationCount'], 1)

    def test_wrong_entity_and_other_flow_do_not_change_own_position(self):
        self.record('33 36', own_identity())
        self.record('33 36', own_identity(entity=99), flow='b')
        raw = bytes.fromhex(MOVEMENTS[0][1])
        self.record('1E 37', raw, flow='b')
        self.assertIsNone(self.own('b')['lastPosition'])
        self.assertIsNone(self.own('a')['lastPosition'])

    def test_repeated_position_updates_timestamp_without_history(self):
        self.record('33 36', own_identity())
        for _ in range(100):
            self.record('2A 38', buff())
        state = self.own()
        self.assertEqual(state['positionObservationCount'], 100)
        self.assertEqual(state['lastPosition']['source']['receivedAt'], self.time)
        self.assertNotIn('history', state)

    def test_position_before_confirmation_is_not_relabelled_retroactively(self):
        self.record('21 36', target())
        self.record('33 36', own_identity())
        self.record('2A 38', buff(), timestamp=200)
        self.record('01 40', environment('01 40'), timestamp=200)
        self.record('02 40', environment('02 40'), timestamp=200)
        self.assertIsNone(self.own()['lastPosition']['mapId'])
        self.record('2A 38', buff(), timestamp=201)
        self.assertEqual(self.own()['lastPosition']['mapId'], 20)

    def test_transition_reset_changed_identity_and_clear_drop_old_points(self):
        self.enter()
        self.record('2A 38', buff())
        epoch = self.own()['ownEpoch']
        self.record('21 36', target(1110))
        state = self.own()
        self.assertGreater(state['ownEpoch'], epoch)
        self.assertIsNone(state['identity'])
        self.assertIsNone(state['currentLocation'])
        self.assertIsNone(state['lastPosition'])
        self.record('33 36', own_identity())
        self.record('2A 38', buff())
        self.record('33 36', own_identity(entity=99))
        self.assertIsNone(self.own()['targetLocation'])
        self.assertIsNone(self.own()['lastPosition'])
        self.assertEqual(self.own()['identity']['entityId'], 99)
        self.roster.reset('a', 'tcp_fin')
        self.assertEqual(self.roster.own_snapshot(), [])
        self.record('33 36', own_identity())
        self.roster.clear()
        self.assertEqual(self.roster.own_snapshot(), [])

    def test_duplicate_identity_requires_new_prepare_after_confirmation(self):
        self.enter()
        self.record('2A 38', buff())
        self.record('33 36', own_identity())
        self.assertIsNone(self.own()['currentLocation'])
        self.assertIsNone(self.own()['lastPosition'])
        self.record('01 40', environment('01 40'))
        self.record('02 40', environment('02 40'))
        self.assertIsNone(self.own()['currentLocation'])

    def test_own_capacity_and_pending_target_do_not_consume_contact_epochs(self):
        self.roster = Roster(max_flows=1)
        self.record('21 36', target(), flow='pending')
        self.roster.apply('actual', contact())
        self.assertEqual(self.roster.snapshot()[0]['key'], 'actual/1/7')
        raw = own_identity()
        event = decode_player_record('33 36', raw)
        self.roster.apply('actual', event)
        self.assertFalse(self.roster.observe_own_record('actual', '33 36', raw, 100, event))
        self.assertEqual(len(self.roster.snapshot()), 1)
        self.assertEqual(len(self.roster.own_snapshot()), 1)

    def test_snapshots_are_deep_copies_and_never_part_of_player_snapshot(self):
        self.enter()
        self.record('2A 38', buff())
        self.roster.apply('a', contact())
        before = self.roster.snapshot()
        own = self.own()
        own['identity']['name'] = 'mutated'
        own['lastPosition']['coordinates']['x'] = 999
        own['currentLocation']['evidence']['target']['fieldOffsets'].clear()
        self.assertEqual(self.own()['identity']['name'], 'OwnHero')
        self.assertEqual(self.own()['lastPosition']['coordinates']['x'], 1)
        self.assertTrue(self.own()['currentLocation']['evidence']['target']['fieldOffsets'])
        self.assertEqual(self.roster.snapshot(), before)
        self.assertNotIn('identity', before[0])

    def test_unreviewed_c2s_sprint_and_targeted_cast_do_not_supply_position(self):
        self.record('33 36', own_identity())
        for opcode in ('41 37', '42 37', '02 38', '28 46', '33 46'):
            self.assertFalse(self.roster.observe_own_record('a', opcode, b'\0' * 40, 100))
        self.assertIsNone(self.own()['lastPosition'])

    def test_malformed_buff_does_not_discard_own_identity(self):
        self.record('33 36', own_identity())
        for bad in (buff()[:-1], buff() + b'\0'):
            self.record('2A 38', bad)
            self.assertIsNone(self.own()['lastPosition'])
            self.assertEqual(self.own()['identity']['entityId'], 12627)

    def test_invalid_api_inputs_do_not_create_context(self):
        state = OwnCharacterObservations()
        event = {'type': 'reset', 'reason': 'map_preparation'}
        for flow, raw, timestamp in (('', target(), 100), ('a', 'bytes', 100),
                                    ('a', target(), math.nan), ('a', target(), True),
                                    ('a', target(), -1), ('a', b'0' * 65537, 100)):
            self.assertFalse(state.observe(flow, '21 36', raw, timestamp, event=event))
        self.assertEqual(state.snapshot(), [])
        with self.assertRaises(ValueError):
            OwnCharacterObservations(max_flows=True)

    def test_internal_programming_error_is_not_swallowed(self):
        self.record('33 36', own_identity())
        with patch('backend.own_character._position', side_effect=RuntimeError('test bug')):
            with self.assertRaisesRegex(RuntimeError, 'test bug'):
                self.record('2A 38', buff())

    def test_service_enrichment_emits_no_new_jsonl_or_sound_and_keeps_health_budget(self):
        enabled_messages, disabled_messages, enabled_sounds, disabled_sounds = [], [], [], []
        enabled = RadarService(enabled_messages.append,
                               play_sound=lambda *args: enabled_sounds.append(args))
        disabled = RadarService(disabled_messages.append,
                                play_sound=lambda *args: disabled_sounds.append(args))
        disabled.roster.observe_own_record = lambda *args: None
        records = [('21 36', target()), ('33 36', own_identity()),
                   ('2A 38', buff()), ('01 40', environment('01 40')),
                   ('02 40', environment('02 40')),
                   ('45 36', contact_identity(name='Contact')),
                   ('1E 37', bytes.fromhex(MOVEMENTS[0][1])),
                   ('01 40', b'\0'), ('2B 38', buff(opcode='2B 38'))]
        for service in (enabled, disabled):
            for sequence, (opcode, body) in enumerate(records):
                service._record('flow', opcode, body, 100 + sequence)
        self.assertEqual(enabled_messages, disabled_messages)
        self.assertEqual(enabled_sounds, disabled_sounds)
        self.assertEqual(enabled.roster.snapshot(), disabled.roster.snapshot())
        self.assertEqual(enabled._format_failures, 0)
        own = enabled.roster.own_snapshot()[0]
        self.assertEqual(own['positionObservationCount'], 3)
        self.assertIsNone(own['currentLocation'])
        enabled._reset('flow', 'tcp_fin')
        self.assertEqual(enabled.roster.own_snapshot(), [])


if __name__ == '__main__':
    unittest.main()
