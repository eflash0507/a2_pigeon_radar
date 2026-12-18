"""ABY-SIDE-01: exact variant boundary, nominal race and service projection."""
import struct
import sys
import tempfile
import unittest
from pathlib import Path

from backend.tests.test_player_appearance import fixture
from backend.player_protocol import ProtocolError, decode_player_record

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radar_service import ALERT_FLAGS, ALERT_SOUNDS, RadarService


def appearance(side=1, race=2, mask=0x17, name='Contact', entity=b'\xce\x21'):
    encoded = name.encode('utf8')
    return (entity + struct.pack('<I', 60829727) + bytes([mask, len(encoded)])
            + encoded + struct.pack('<I', 11) + bytes([race, 1, side])
            + b'\x00\x00')


class AbyssSideTests(unittest.TestCase):
    def test_side_overrides_nominal_race_in_both_directions(self):
        for race, side in ((2, 1), (1, 2), (2, 2), (1, 1)):
            event = decode_player_record('45 36', appearance(side, race))
            self.assertEqual(event['factionCode'], side)
            self.assertEqual(event['nominalFactionCode'], race)
            self.assertEqual(event['abyssSideRaw'], side)

    def test_low_bits_and_unknown_side_fallback_keep_raw_byte(self):
        for raw, projected in ((0x81, 1), (0xfa, 2), (0, 2), (3, 2), (7, 2), (0xf8, 2)):
            event = decode_player_record('45 36', appearance(raw))
            self.assertEqual(event['factionCode'], projected)
            self.assertEqual(event['abyssSideRaw'], raw)
            self.assertEqual(event['nominalFactionCode'], 2)
        self.assertEqual(decode_player_record('45 36', appearance(0, 9))['factionCode'], 9)

    def test_standard_mask_does_not_read_state_byte_as_side(self):
        event = decode_player_record('45 36', appearance(1, mask=7))
        self.assertEqual(event['factionCode'], 2)
        self.assertNotIn('abyssSideRaw', event)
        self.assertNotIn('nominalFactionCode', event)

    def test_dynamic_utf8_and_entity_offsets(self):
        for name in ('A', 'Петоводка', 'Contact très long'):
            for entity, expected in ((b'!', 33), (b'\xce\x21', 4302), (b'\x80\x80\x01', 16384)):
                event = decode_player_record('45 36', appearance(name=name, entity=entity))
                self.assertEqual((event['entityId'], event['name'], event['factionCode']),
                                 (expected, name, 1))

    def test_missing_side_is_rejected_without_reading_past_prefix(self):
        raw = appearance()[:-3]  # remove side and the two state bytes
        with self.assertRaisesRegex(ProtocolError, 'match side'):
            decode_player_record('45 36', raw)
        self.assertEqual(decode_player_record('45 36', raw + b'\x01')['factionCode'], 1)

    def test_service_uses_side_for_new_contact_and_keeps_update_silent(self):
        messages, sounds = [], []
        service = RadarService(messages.append,
                               play_sound=lambda sound, flags: sounds.append((sound, flags)))
        service.initialize()
        service._record('test', '45 36', appearance(), 0)
        first = service.roster.snapshot()[0]
        self.assertEqual((first['factionCode'], first['entityId']), (1, 4302))
        self.assertEqual(sounds, [(ALERT_SOUNDS[1], ALERT_FLAGS)])
        service._record('test', '45 36', appearance(side=2), 1)
        second = service.roster.snapshot()[0]
        self.assertEqual(second['key'], first['key'])
        self.assertEqual(second['factionCode'], 2)
        self.assertEqual(len(sounds), 1)
        service._record('test', '47 36', b'\xce\x21\x01\x00', 2)
        self.assertEqual(service.roster.snapshot(), [])
        service.set_sound_settings(False, True)
        service._record('test', '45 36', appearance(), 3)
        self.assertEqual(service.roster.snapshot()[0]['factionCode'], 1)
        self.assertEqual(sounds, [(ALERT_SOUNDS[1], ALERT_FLAGS), (None, 0)])
        self.assertFalse(any(m.get('status') == 'error' for m in messages))
        service.close()


def match_player(server, side, entity=33):
    body, prefix = fixture(side=side, guild=None, effects=0)
    data = bytearray(body)
    data[0] = entity
    data[1] |= 1  # optional server after state, two one-byte HPs and resources
    offset = prefix + struct.calcsize('<HffffHB') + 2 + 13 * 4
    data[offset:offset] = struct.pack('<H', server)
    return bytes(data)


def character(server):
    return (b'\x07' + struct.pack('<I', 0) + b'\x3f\x03Me!'
            + struct.pack('<HIBI', server, 22, 2, 45))


class OriginServerTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name) / 'origin_server.json'
        self.sounds, self.messages = [], []

    def reader(self):
        def effects(*_):
            return {'decode_status': 'decoded', 'event_type': 'direct_effect_records',
                    'fields': {'records': [{'actor_entity_id_raw': who, 'target_entity_id_raw': 7}
                                           for who in (33, 34)]}}

        service = RadarService(self.messages.append, pvp_decoder=effects,
                               play_sound=lambda s, _: self.sounds.append(s) if s else None)
        service.enable_origin_cache(self.path)
        self.addCleanup(service.close)
        return service

    def codes(self, service):
        self.assertFalse(any(m.get('status') == 'error' for m in self.messages))
        return {p['entityId']: p['factionCode'] for p in service.roster.snapshot()}

    def test_reload_enemy_first_then_reverse_on_next_match(self):
        self.reader()._record('login', '33 36', character(777), 0)
        self.assertEqual(self.path.read_bytes(), b'777')
        svc = self.reader()
        for own in (1, 2):
            svc._record('f', '45 36', match_player(888, 3 - own), 1)
            svc._record('f', '45 36', match_player(777, 0x80 | own, 34), 2)
            self.assertEqual(self.codes(svc), {33: 1, 34: 2})
            self.assertEqual(self.sounds[-2:], [ALERT_SOUNDS[1], ALERT_SOUNDS[2]])
            self.assertNotIn('serverId', str(self.messages))
            self.assertNotIn('abyssServerId', str(self.messages))
            svc._record('f', '04 38', b'', 3)
            self.assertFalse(any(m.get('entries') for m in self.messages))
            svc._reset('f', 'map_preparation')
        self.assertEqual(self.path.read_bytes(), b'777')

    def test_pending_then_own_correction_keeps_card_keys_and_history_consistent(self):
        svc = self.reader()
        svc._record('f', '45 36', match_player(777, 1), 1)
        svc._record('f', '45 36', match_player(888, 2, 34), 2)
        self.assertEqual(self.codes(svc), {33: 0, 34: 0})
        before = svc.roster.snapshot()
        svc._record('f', '33 36', character(777), 3)
        self.assertEqual(self.codes(svc), {33: 2, 34: 1})
        for card in before:
            card['factionCode'] = self.codes(svc)[card['entityId']]
        self.assertEqual(svc.roster.snapshot(), before)
        svc._record('f', '04 38', b'', 4)
        encounters = [m['entries'] for m in self.messages if m.get('entries')]
        self.assertEqual([x['opponent']['entityId'] for x in encounters[-1]], [34])
        svc._record('f', '33 36', character(888), 5)
        self.assertEqual(self.codes(svc), {33: 1, 34: 2})
        self.assertEqual(self.path.read_bytes(), b'888')
        self.assertFalse(self.sounds)

    def test_next_arrival_can_use_new_profile_but_cannot_bind_other_flow(self):
        svc = self.reader()
        svc._record('match', '45 36', match_player(888, 2), 1)
        svc._record('login', '33 36', character(777), 2)
        self.assertEqual(self.codes(svc), {33: 0})
        svc._record('match', '45 36', match_player(777, 1, 34), 3)
        self.assertEqual(self.codes(svc), {33: 1, 34: 2})
        self.assertEqual(self.sounds, [ALERT_SOUNDS[2]])
        self.assertIsNone(svc.roster.ely_key('match', 7, 33))

    def test_bad_cache_standard_mask_and_read_only_profile(self):
        for bad in (b'{', b'true', b'0', b'65536', b'7' * 64):
            self.path.write_bytes(bad)
            svc = self.reader()
            svc._record('f', '45 36', match_player(888, 1), 1)
            self.assertEqual(self.codes(svc), {33: 0})
        self.assertFalse(self.sounds)
        self.path = self.path / 'blocked'
        svc = self.reader()
        svc._record('f', '33 36', character(777), 1)
        svc._record('f', '45 36', match_player(777, 1), 2)
        self.assertEqual(self.codes(svc), {33: 2})
        svc._record('f', '45 36', appearance(mask=7, race=1, entity=b'!'), 3)
        self.assertEqual(self.codes(svc), {33: 1})
        self.assertEqual(self.sounds, [ALERT_SOUNDS[2]])

    def test_no_anchor_then_conflict_and_removal(self):
        svc = self.reader()
        svc._record('f', '33 36', character(777), 1)
        svc._record('f', '45 36', appearance(side=1), 2)
        svc._record('f', '45 36', match_player(777, 3), 3)
        self.assertEqual(self.codes(svc), {4302: 0, 33: 0})
        svc._record('f', '45 36', match_player(777, 1, 34), 4)
        self.assertEqual(self.codes(svc), {4302: 2, 33: 0, 34: 2})
        svc._record('f', '47 36', b'\xce\x21\x01\x00', 5)
        svc._record('f', '45 36', match_player(777, 2, 35), 6)
        self.assertEqual(self.codes(svc), {33: 0, 34: 0, 35: 0})
        self.assertEqual(self.sounds, [ALERT_SOUNDS[2]])


if __name__ == '__main__':
    unittest.main()
