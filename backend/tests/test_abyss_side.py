"""ABY-SIDE-01: exact variant boundary, nominal race and service projection."""
import struct
import sys
import unittest
from pathlib import Path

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


if __name__ == '__main__':
    unittest.main()
