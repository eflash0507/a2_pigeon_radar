from copy import deepcopy
from pathlib import Path
import struct
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.player_health import decode_health_record
from backend.player_protocol import decode_player_record
from backend.player_roster import Roster
from backend.player_appearance import empty_appearance
from backend.tests.test_player_protocol import identity
from backend.tests.test_player_roster import player
from radar_service import RadarService


def varint(value):
    out = bytearray()
    while True:
        byte = value & 127
        value >>= 7
        out.append(byte | (128 if value else 0))
        if not value:
            return bytes(out)


def packet(entity=33, groups=((2, ((0, 100), (7, 200))),)):
    out = varint(entity) + bytes((sum(bit for bit, _ in groups),))
    for bit, entries in groups:
        out += varint(len(entries))
        for resource, value in entries:
            out += bytes((resource,)) + struct.pack('<i' if bit == 1 else '<q', value)
    return out


def update(**changes):
    return {'type': 'health', 'entityId': 1, 'changes': changes}


RECORDED = (
    # Exact complete bodies from our Global capture records, not encoded fixtures.
    (2676, {'hp': 24519, 'hpMax': 24519}, 'f414020200c75f00000000000007c75f000000000000'),
    (14690, {'hp': 23303}, 'e272020100075b000000000000'),
    (12836, {'hp': 16764}, 'a4640201007c41000000000000'),
    (4302, {'hp': 39650, 'hpMax': 39650}, 'ce21020200e29a00000000000007e29a000000000000'),
    (11916, {'hp': 33367}, '8c5d0201005782000000000000'),
)


class HealthProtocolTests(unittest.TestCase):
    def test_exact_recorded_bodies_and_complete_consumption(self):
        for entity, changes, body_hex in RECORDED:
            body = bytes.fromhex(body_hex)
            expected = {'type': 'health', 'entityId': entity, 'changes': changes}
            self.assertEqual(decode_health_record('00 8D', body), expected)
            self.assertEqual(decode_player_record('008d', body), expected)
            for malformed in [body[:i] for i in range(len(body))] + [body+b'\x00']:
                self.assertIsNone(decode_player_record('00 8D', malformed), malformed.hex())

    def test_all_group_masks_partial_fields_and_unrelated_resources(self):
        for groups, expected in (
            (((1, ((0, 100),)),), {'hp': 100}),
            (((1, ((7, 200),)),), {'hpMax': 200}),
            (((2, ((0, 100),)),), {'hp': 100}),
            (((2, ((7, 200),)),), {'hpMax': 200}),
            (((1, ((0, 100), (1, 900))), (2, ((7, 200), (6, 10000)))), {'hp': 100, 'hpMax': 200}),
        ):
            body = packet(groups=groups)
            self.assertEqual(decode_player_record('00 8D', body),
                             {'type': 'health', 'entityId': 33, 'changes': expected})
        self.assertIsNone(decode_player_record('00 8D', packet(groups=((2, ((1, 500), (6, 900))),))))
        self.assertIsNone(decode_health_record('21 8D', packet()))

    def test_unknown_values_clear_only_their_field_and_bounds_are_exact(self):
        for bit, value, expected in (
            (1, 0, 0), (1, 0x7fffffff, 0x7fffffff), (1, -1, None),
            (2, 0xffffffff, 0xffffffff), (2, 0x100000000, None),
            (2, -1, None), (2, 0x7fffffffffffffff, None),
        ):
            for resource, field in ((0, 'hp'), (7, 'hpMax')):
                body = packet(groups=((bit, ((resource, value),)),))
                self.assertEqual(decode_player_record('00 8D', body)['changes'], {field: expected})
        body = packet(groups=((2, ((0, -1), (7, 200))),))
        self.assertEqual(decode_player_record('00 8D', body)['changes'], {'hp': None, 'hpMax': 200})

    def test_duplicate_health_fields_reject_entire_notification(self):
        for groups in (
            ((2, ((0, 100), (0, 100), (7, 200))),),
            ((2, ((7, 200), (7, 300))),),
            ((1, ((0, 100),)), (2, ((0, 100), (7, 200)))),
            ((1, ((7, 200),)), (2, ((0, 100), (7, 200)))),
        ):
            self.assertIsNone(decode_player_record('00 8D', packet(groups=groups)))

    def test_identifier_mask_and_canonical_count_bounds(self):
        body = packet()
        for entity in (1, 0xffffffff):
            self.assertEqual(decode_player_record('00 8D', packet(entity))['entityId'], entity)
        for prefix in (b'\x00', b'\xa1\x00', b'\xff\xff\xff\xff\x10'):
            self.assertIsNone(decode_player_record('00 8D', prefix+body[1:]))
        for mask in (0, 4, 7, 255):
            self.assertIsNone(decode_player_record('00 8D', body[:1]+bytes((mask,))+body[2:]))
        for count in (b'\x00', b'\x82\x00', b'\x81\x01', b'\xff\xff\xff\xff\x10'):
            self.assertIsNone(decode_player_record('00 8D', body[:2]+count+body[3:]))
        entries = ((12, 0),)*127 + ((0, 12),)
        self.assertEqual(decode_player_record('00 8D', packet(groups=((1, entries),)))['changes'], {'hp': 12})
        self.assertIsNone(decode_player_record('00 8D', packet(groups=((1, entries+((13, 0),)),))))


class HealthRosterTests(unittest.TestCase):
    def test_partial_live_values_seed_once_from_this_presence_then_track_updates(self):
        roster = Roster()
        appearance = {**empty_appearance(), 'hp': '90', 'hpMax': '100', 'hpPercent': 90.0}
        roster.apply('a', {**player(), 'appearance': appearance})
        before = roster.snapshot()
        self.assertNotIn('health', before[0])
        self.assertTrue(roster.apply('a', update(hp=80)))
        self.assertEqual(roster.snapshot()[0]['health'], {'hp': '80', 'hpMax': '100', 'hpPercent': 80.0})
        roster.apply('a', update(hpMax=200))
        self.assertEqual(roster.snapshot()[0]['health'], {'hp': '80', 'hpMax': '200', 'hpPercent': 40.0})
        expected = deepcopy(before)
        expected[0]['health'] = {'hp': '80', 'hpMax': '200', 'hpPercent': 40.0}
        self.assertEqual(roster.snapshot(), expected)
        self.assertFalse(roster.apply('a', update(hp=80, hpMax=200)))
        readback = roster.snapshot()
        readback[0]['health']['hp'] = '999'
        self.assertEqual(roster.snapshot(), expected)

    def test_unknown_received_field_never_revives_appearance_and_large_seed_is_exact(self):
        roster = Roster()
        maximum = (1 << 63) - 1
        appearance = {**empty_appearance(), 'hp': str(maximum),
                      'hpMax': str(maximum), 'hpPercent': 100.0}
        roster.apply('a', {**player(), 'appearance': appearance})
        roster.apply('a', update(hp=1))
        self.assertEqual(roster.snapshot()[0]['health'],
                         {'hp': '1', 'hpMax': str(maximum), 'hpPercent': 100.0/maximum})
        roster.apply('a', update(hpMax=None))
        roster.apply('a', update(hp=2))
        self.assertEqual(roster.snapshot()[0]['health'], {'hp': '2', 'hpMax': None, 'hpPercent': None})
        roster.apply('a', update(hp=None, hpMax=100))
        self.assertEqual(roster.snapshot()[0]['health'], {'hp': None, 'hpMax': '100', 'hpPercent': None})
        roster.apply('a', {**player(), 'appearance': appearance})
        self.assertNotIn('health', roster.snapshot()[0])
        roster.apply('a', update(hpMax=100))
        self.assertEqual(roster.snapshot()[0]['health'],
                         {'hp': str(maximum), 'hpMax': '100', 'hpPercent': None})

    def test_zero_unknown_and_incoherent_ratios(self):
        roster = Roster()
        roster.apply('a', player())
        for changes, expected in (
            ({'hpMax': 200}, {'hp': None, 'hpMax': '200', 'hpPercent': None}),
            ({'hp': 0}, {'hp': '0', 'hpMax': '200', 'hpPercent': 0.0}),
            ({'hp': 250}, {'hp': '250', 'hpMax': '200', 'hpPercent': None}),
            ({'hpMax': 250}, {'hp': '250', 'hpMax': '250', 'hpPercent': 100.0}),
            ({'hpMax': 0}, {'hp': '250', 'hpMax': '0', 'hpPercent': None}),
            ({'hp': None}, {'hp': None, 'hpMax': '0', 'hpPercent': None}),
            ({'hpMax': None}, {'hp': None, 'hpMax': None, 'hpPercent': None}),
            ({'hp': 0xffffffff, 'hpMax': 0xffffffff}, {'hp': '4294967295', 'hpMax': '4294967295', 'hpPercent': 100.0}),
        ):
            roster.apply('a', update(**changes))
            self.assertEqual(roster.snapshot()[0]['health'], expected)
        self.assertTrue(roster.contains('a', 1))  # Zero HP never implied disappearance.

    def test_presence_flow_epoch_and_new_appearance_isolation(self):
        roster = Roster(max_flows=2)
        event = update(hp=1, hpMax=2)
        self.assertFalse(roster.apply('unknown', event))
        roster.apply('a', {'type': 'self', 'entityId': 1})
        self.assertFalse(roster.apply('a', event))
        roster.apply('b', player())
        self.assertTrue(roster.apply('b', event))
        old_key = roster.snapshot()[0]['key']
        roster.apply('b', player())
        self.assertNotIn('health', roster.snapshot()[0])
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 2)
        roster.apply('b', event)
        roster.apply('b', {'type': 'remove', 'entityId': 1})
        self.assertFalse(roster.apply('b', event))
        roster.apply('b', player())
        self.assertNotIn('health', roster.snapshot()[0])
        roster.reset('b')
        self.assertFalse(roster.apply('b', event))
        roster.apply('b', player())
        self.assertNotEqual(roster.snapshot()[0]['key'], old_key)
        self.assertNotIn('health', roster.snapshot()[0])
        roster.clear()
        self.assertFalse(roster.apply('b', event))

    def test_invalid_internal_events_do_not_mutate_and_inputs_are_copied(self):
        roster = Roster()
        roster.apply('a', player())
        before = roster.snapshot()
        for changes in (None, {}, {'cp': 1}, {'hp': True}, {'hp': '12'},
                        {'hp': -1}, {'hpMax': 0x100000000}, {'hpPercent': 50}):
            with self.assertRaises(ValueError):
                roster.apply('a', {'type': 'health', 'entityId': 1, 'changes': changes})
            self.assertEqual(roster.snapshot(), before)
        event = update(hp=10, hpMax=20)
        roster.apply('a', event)
        event['changes']['hp'] = 999
        self.assertEqual(roster.snapshot()[0]['health']['hp'], '10')
        roster.apply('a', player(2))
        self.assertEqual(roster.snapshot()[1]['lastAppearanceSequence'], 2)


class HealthServiceTests(unittest.TestCase):
    def test_health_is_silent_and_does_not_change_presence_activity_or_order(self):
        messages, sounds = [], []
        service = RadarService(messages.append, play_sound=lambda *args: sounds.append(args))
        service._record('a', '00 8D', packet(), 0)
        self.assertEqual(messages, [])
        service._record('a', '45 36', identity(), 1)
        original = service.roster.snapshot()[0]
        service._record('a', '00 8D', packet(groups=((2, ((0, 100),)),)), 2)
        self.assertIsNone(service.roster.snapshot()[0]['health']['hpPercent'])
        service._record('a', '00 8D', packet(), 3)
        current = service.roster.snapshot()[0]
        self.assertEqual(current['health'], {'hp': '100', 'hpMax': '200', 'hpPercent': 50.0})
        self.assertEqual({k:v for k,v in current.items() if k != 'health'}, original)
        revision = service.revision
        for body in (packet(), packet()+b'\x00', b'\x21',
                     packet(groups=((2, ((0, 100), (0, 200))),)),
                     packet(groups=((2, ((1, 500),)),))):
            service._record('a', '00 8D', body, 4)
        self.assertEqual(service.revision, revision)
        self.assertEqual(service.roster.snapshot()[0], current)
        service._record('a', '00 8D', packet(groups=((2, ((0, 0),)),)), 5)
        self.assertEqual(service.roster.snapshot()[0]['health']['hpPercent'], 0.0)
        self.assertEqual(len(sounds), 1)
        self.assertFalse(any(row.get('status') == 'error' for row in messages))
        service._record('a', '47 36', b'\x21\x01\x00', 6)
        service._record('a', '00 8D', packet(), 7)
        self.assertEqual(service.roster.snapshot(), [])
        self.assertEqual(len(sounds), 1)


if __name__ == '__main__':
    unittest.main()
