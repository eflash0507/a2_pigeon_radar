from copy import deepcopy
from pathlib import Path
import sys
import struct
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from backend.player_activity import decode_activity_record
from backend.player_protocol import decode_player_record
from backend.player_roster import Roster
from backend.player_appearance import empty_appearance
from backend.tests.test_player_protocol import identity
from backend.tests.test_player_roster import player
from radar_service import RadarService


def combat(entity=33, state=1):
    value = entity
    raw = bytearray()
    while True:
        byte = value & 127
        value >>= 7
        raw.append(byte | (128 if value else 0))
        if not value:
            return bytes(raw) + bytes((0, state))


# Raw bodies from the nine-capture flight audit (2026-12-09). They exercise the
# actual layouts independently of a synthetic encoder matching the decoder.
MOVEMENTS = (
    ('1A 37', 1225, False, 'c9090000580dcc45bc530fc4008068c43e51'),
    ('1A 37', 15441, False, 'd1780c0044ca9d45e9187343004066c4209a010100000000000000'),
    ('1A 37', 35917, True, 'cd980200073d769b45e3855c43ce1b56c4d2be'),
    ('1B 37', 1031, False, '87080503022de34570aeb8420e9e65c4d38ad38a'),
    ('1B 37', 24868, False, 'a4c201041491afc6d8c7cbc500baa746b449b44901'),
    ('1C 37', 1827, False, 'a30e01016813dc45568515c2797565c4539f539f'),
    ('1C 37', 24868, False, 'a4c2010407edafc632dcc5c500c8a746b449b44901'),
    ('1D 37', 1031, False, '87082f03bfeefeff8aff8a'),
    ('1D 37', 21671, False, 'a7a90120f551f55101'),
    ('20 37', 15441, False, 'd1780bbb076ad77b99150bc47f016442bf0d344401'),
    ('20 37', 1225, False, 'c90900ddcb2f0000000000000000b7b2e2c3'),
    ('28 37', 22510, True, 'eeaf0104296b84454e9d544400805bc4d41efc43fe5e0ac4472f2e421bde01'),
    ('28 37', 7912, True, 'e83d07039d3756c7616b5cc7192653467cdc7c445da42841000000006d0003'),
    ('29 37', 35917, True, 'cd98020303caa29f45f0f09542c95253c42daa22c34df83644b06f9ec1e948'),
    ('29 37', 35917, True, 'cd98020244a69c45aa102744a84f59c4b07c8fc20a7b3ac4e0e5f64118bc01'),
    ('2A 37', 35917, True, 'cd98021f03f5490a390edfc28bbb37445263c7422346'),
    ('2A 37', 22510, True, 'eeaf011e32c9044b1afc430f610ac4ef2e2e421ade01'),
    ('2A 37', 838, True, 'c60601018cf3afc45757424400000000716b'),
    ('2E 37', 1788, None, 'fc0d73a5660301012bd2e345d8bb9bc2900d66c4103569bfcc30d33e00000000005add46fc060000140ac6c27b7c5f410000000001'),
    ('2E 37', 9706, None, 'ea4b339a37d8000154d88c459a2491c44f5369c45e3f693f3f03d33e0000000000e08045ea2500006c3184457c959fc400c069c4'),
    ('2F 37', 1788, None, 'fc0d025c20dc45f7882cc2a37f65c48a7d7dbffd070f3e00000000005add4601'),
    ('2F 37', 9706, None, 'ea4b0054d88c459a2491c44f5369c4950e6b3f86d2ca3e0000000000e08045'),
)


def movement_for_contact(opcode):
    raw = bytes.fromhex(next(row[3] for row in MOVEMENTS if row[0] == opcode))
    prefix_size = next(i+1 for i,byte in enumerate(raw) if byte < 128)
    return b'\x21' + raw[prefix_size:]


class ActivityProtocolTests(unittest.TestCase):
    def test_recorded_movement_modes_are_exact_and_optional(self):
        for opcode,entity,flying,body_hex in MOVEMENTS:
            body = bytes.fromhex(body_hex)
            with self.subTest(opcode=opcode,body=body_hex):
                self.assertEqual(decode_player_record(opcode,body),
                    {'type':'activity','entityId':entity,'changes':{'isFlying':flying}})
                for invalid in [body[:i] for i in range(len(body))] + [body+b'\x00']:
                    self.assertIsNone(decode_player_record(opcode,invalid),invalid.hex())
                end = next(i+1 for i,b in enumerate(body) if b<128)
                for prefix in (b'\x00',b'\xa1\x00',b'\xff\xff\xff\xff\x10'):
                    self.assertIsNone(decode_player_record(opcode,prefix+body[end:]))
                unsupported_mask = body[:end] + bytes((body[end] | 0x80,)) + body[end+1:]
                self.assertIsNone(decode_player_record(opcode,unsupported_mask))

    def test_stationary_flight_unknown_state_and_strict_stop_layout(self):
        body = movement_for_contact('1A 37')
        for state,expected in ((0,False),(7,True),(8,None),(255,None)):
            altered = body[:2] + bytes((state,)) + body[3:]
            self.assertEqual(decode_player_record('1A 37',altered)['changes'],{'isFlying':expected})
        # Local-coordinate mode was not validated; it cannot change activity.
        self.assertIsNone(decode_player_record('1A 37',body[:1]+b'\x02'+body[2:]))
        penalty = bytes.fromhex(MOVEMENTS[1][3])
        self.assertIsNone(decode_player_record('1A 37',penalty[:18]+b'\x02'+penalty[19:]))
        for value in (float('nan'),float('inf'),float('-inf')):
            malformed = body[:3] + struct.pack('<f',value) + body[7:]
            self.assertIsNone(decode_player_record('1A 37',malformed))
        forward = movement_for_contact('2F 37')
        self.assertIsNone(decode_player_record('2F 37',forward[:-1]+b'\x02'))

    def test_combat_exact_and_unknown_state(self):
        for entity in (1, 33, 10479, 0xffffffff):
            for state, expected in ((0, False), (1, True), (2, None), (255, None)):
                event = {'type':'activity', 'entityId':entity,
                         'changes':{'inCombat':expected}}
                self.assertEqual(decode_activity_record('21 8D', combat(entity,state)), event)
                self.assertEqual(decode_player_record('218d', combat(entity,state)), event)

    def test_invalid_optional_record_is_ignored(self):
        body = combat(10479)
        for invalid in [body[:i] for i in range(len(body))] + [
                body+b'\x00', b'\x00\x00\x01', b'\xa1\x00\x00\x01',
                b'\xff\xff\xff\xff\x10\x00\x01', b'\x21\x01\x01']:
            self.assertIsNone(decode_player_record('21 8D',invalid), invalid.hex())
        self.assertIsNone(decode_player_record('02 38', b'opaque skill'))


class ActivityRosterTests(unittest.TestCase):
    def test_updates_are_isolated_partial_copied_and_do_not_reorder(self):
        roster = Roster()
        appearance = {**empty_appearance(), 'inCombat':True, 'movementCode':8}
        roster.apply('a', {**player(), 'appearance':appearance})
        roster.apply('a', player(2))
        roster.apply('b', player())
        before = roster.snapshot()
        first = before[0]
        self.assertEqual(first['activity'], {'inCombat':True,'isFlying':True})
        changes = {'inCombat':False}
        self.assertTrue(roster.apply('a', {'type':'activity','entityId':1,'changes':changes}))
        changes['inCombat'] = True
        after = roster.snapshot()
        expected = deepcopy(before)
        expected[0]['activity']['inCombat'] = False
        self.assertEqual(after, expected)
        self.assertEqual(after[0]['appearance'], appearance)
        self.assertFalse(roster.apply('a', {'type':'activity','entityId':1,'changes':{'inCombat':False}}))
        after[0]['activity']['isFlying'] = False
        self.assertTrue(roster.snapshot()[0]['activity']['isFlying'])
        self.assertTrue(roster.apply('a', {'type':'activity','entityId':1,'changes':{'inCombat':None}}))
        self.assertIsNone(roster.snapshot()[0]['activity']['inCombat'])
        roster.apply('a', player(3))
        self.assertEqual(roster.snapshot()[2]['lastAppearanceSequence'], 4)

    def test_unknown_self_removed_and_reset_entities_never_create_contexts(self):
        roster = Roster(max_flows=1)
        event = {'type':'activity','entityId':1,'changes':{'inCombat':True}}
        self.assertFalse(roster.apply('unseen',event))
        roster.apply('a', {'type':'self','entityId':1})
        self.assertFalse(roster.apply('a',event))
        roster.apply('a', player(2))
        event['entityId'] = 2
        self.assertFalse(roster.apply('unseen',event))
        roster.apply('a', {'type':'remove','entityId':2})
        self.assertFalse(roster.apply('a',event))
        roster.apply('a', player(2))
        self.assertTrue(roster.apply('a',event))
        previous_key = roster.snapshot()[0]['key']
        roster.reset('a')
        self.assertFalse(roster.apply('a',event))
        roster.apply('a', player(2))
        self.assertNotEqual(roster.snapshot()[0]['key'],previous_key)
        self.assertEqual(roster.snapshot()[0]['activity'],{'inCombat':None,'isFlying':None})
        roster.clear()
        self.assertFalse(roster.apply('a',event))

    def test_new_appearance_replaces_activity_without_inheriting_unknowns(self):
        roster = Roster()
        roster.apply('a',{**player(),'appearance':{**empty_appearance(),'inCombat':True,'movementCode':7}})
        roster.apply('a',{'type':'activity','entityId':1,'changes':{'inCombat':False,'isFlying':False}})
        roster.apply('a',{**player(),'appearance':empty_appearance()})
        self.assertEqual(roster.snapshot()[0]['activity'],{'inCombat':None,'isFlying':None})
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'],2)
        roster.apply('a',player())
        self.assertEqual(roster.snapshot()[0]['activity'],{'inCombat':None,'isFlying':None})

    def test_invalid_activity_does_not_mutate_or_consume_sequence(self):
        roster = Roster()
        roster.apply('a',player())
        before = roster.snapshot()
        for changes in (None, {}, {'cp':1}, {'inCombat':1}, {'isFlying':'true'}, {'inCombat':False,'extra':None}):
            with self.assertRaises(ValueError):
                roster.apply('a',{'type':'activity','entityId':1,'changes':changes})
            self.assertEqual(roster.snapshot(),before)


class ActivityServiceTests(unittest.TestCase):
    def test_flight_and_combat_change_independently_without_reappearance_or_sound(self):
        messages,sounds = [],[]
        service = RadarService(messages.append,play_sound=lambda *args:sounds.append(args))
        service._record('a','28 37',movement_for_contact('28 37'),0)
        self.assertEqual(messages,[])
        service._record('a','45 36',identity(),1)
        original = service.roster.snapshot()[0]
        service._record('a','21 8D',combat(),2)
        service._record('a','28 37',movement_for_contact('28 37'),3)
        self.assertEqual(service.roster.snapshot()[0]['activity'],{'inCombat':True,'isFlying':True})
        before_stop = service.revision
        stop = movement_for_contact('1A 37')
        air_stop = stop[:2]+b'\x07'+stop[3:]
        service._record('a','1A 37',air_stop,4)
        service._record('a','29 37',movement_for_contact('29 37'),5)
        self.assertEqual(service.revision,before_stop)
        for opcode,expected in [('20 37',False),('28 37',True),('1A 37',False),
                                ('28 37',True),('1D 37',False),('28 37',True),('2F 37',None)]:
            service._record('a',opcode,movement_for_contact(opcode),6)
            contact = service.roster.snapshot()[0]
            self.assertEqual(contact['activity'],{'inCombat':True,'isFlying':expected})
            self.assertEqual(contact['appearance'],original['appearance'])
            self.assertEqual(contact['lastAppearanceSequence'],original['lastAppearanceSequence'])
        self.assertEqual(len(sounds),1)
        service._record('a','21 8D',combat(state=0),7)
        self.assertEqual(service.roster.snapshot()[0]['activity'],{'inCombat':False,'isFlying':None})
        service._record('a','47 36',b'\x21\x01\x00',8)
        service._record('a','28 37',movement_for_contact('28 37'),9)
        self.assertEqual(service.roster.snapshot(),[])
        self.assertEqual(len(sounds),1)

    def test_updates_are_silent_and_invalid_optional_data_preserves_presence(self):
        messages, sounds = [], []
        service = RadarService(messages.append,play_sound=lambda *args:sounds.append(args))
        service._record('a','21 8D',combat(),0)
        self.assertEqual(service.roster.snapshot(),[])
        self.assertEqual(messages,[])
        service._record('a','45 36',identity(),1)
        original = service.roster.snapshot()
        self.assertEqual(len(sounds),1)
        revision = service.revision
        for state in (1,0,2):
            service._record('a','21 8D',combat(state=state),2)
            self.assertEqual(service.roster.snapshot()[0]['activity']['inCombat'],{0:False,1:True}.get(state))
        self.assertEqual(service.revision,revision+3)
        stable = service.roster.snapshot()
        for op,body in [('21 8D',combat(state=2)),('21 8D',combat()+b'\x00'),('21 8D',b'\x21')]:
            service._record('a',op,body,3)
        self.assertEqual(service.roster.snapshot(),stable)
        self.assertEqual(service.revision,revision+3)
        self.assertEqual(len(sounds),1)
        self.assertFalse(any(row.get('status')=='error' for row in messages))
        self.assertEqual(stable[0]['appearance'],original[0]['appearance'])
        self.assertEqual(stable[0]['lastAppearanceSequence'],original[0]['lastAppearanceSequence'])
        service._record('a','47 36',b'\x21\x01\x00',4)
        service._record('a','21 8D',combat(),5)
        self.assertEqual(service.roster.snapshot(),[])
        self.assertEqual(len(sounds),1)


if __name__=='__main__':
    unittest.main()
