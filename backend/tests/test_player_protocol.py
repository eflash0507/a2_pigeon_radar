import struct
import unittest
import hashlib
import json
from pathlib import Path
import tempfile
from backend.player_protocol import ProtocolError, class_key, decode_player_record, verify_vendor

def identity(name='Петоводка', faction=1, code=22, own=False):
    encoded = name.encode('utf8')
    prefix = b'!' + struct.pack('<I', 0) + bytes([55 if own else 7, len(encoded)]) + encoded
    if own:
        return prefix + struct.pack('<HI', 2301, code) + bytes([faction]) + struct.pack('<I', 50)
    return prefix + struct.pack('<I', code) + bytes([faction, 2])

class PlayerProtocolTests(unittest.TestCase):

    def test_identity_faction_class_and_unicode(self):
        e = decode_player_record('4536', identity())
        self.assertEqual(e, {'type': 'upsert', 'entityId': 33, 'name': 'Петоводка', 'factionCode': 1, 'classCode': 22, 'classKey': 'elementalist'})
        own = decode_player_record('33 36', identity('anavO', 2, 22, True))
        self.assertEqual(own['type'], 'self')
        self.assertEqual(own['factionCode'], 2)

    def test_unknown_codes_and_roster_not_skill_mapping(self):
        e = decode_player_record('45 36', identity(faction=9, code=99))
        self.assertEqual(e['factionCode'], 9)
        self.assertEqual(e['classKey'], 'unknown')
        self.assertEqual(class_key(13), 'ranger')
        self.assertEqual(class_key(17), 'assassin')
        self.assertEqual(class_key(34), 'chanter')
        self.assertEqual(class_key(7), 'gladiator')

    def test_truncation_utf8_mask_and_api_rejected(self):
        raw = identity()
        for end in range(len(raw)):
            with self.assertRaises(ProtocolError, msg=str(end)):
                decode_player_record('45 36', raw[:end])
        bad = bytearray(raw)
        bad[5] = 3
        with self.assertRaises(ProtocolError):
            decode_player_record('45 36', bad)
        bad = bytearray(raw)
        bad[7] = 255
        with self.assertRaises(ProtocolError):
            decode_player_record('45 36', bad)
        with self.assertRaises(ProtocolError):
            decode_player_record('45 36', 100)
        with self.assertRaises(ProtocolError):
            decode_player_record('xx', raw)

    def test_47_exact_not_list_and_42_ignored(self):
        e = decode_player_record('47 36', bytes.fromhex('e7780100'))
        self.assertEqual(e, {'type': 'remove', 'entityId': 15463, 'reasonCode': 1, 'effectCode': 0})
        for raw in ('e778', 'e77801', 'e778010000', 'e7780180', '80000100', '000100', 'ffffffff100100'):
            with self.assertRaises(ProtocolError, msg=raw):
                decode_player_record('47 36', bytes.fromhex(raw))
        self.assertIsNone(decode_player_record('42 36', bytes.fromhex('e7780007')))
        self.assertIsNone(decode_player_record('04 8D', b''))

    def test_21_only_complete_validated_form_resets(self):
        body = struct.pack('<iiqffffBBq', 1, 901, 10, 1, 2, 3, 4, 0, 0, 0) + b'\x00\x00\x00\x00'
        self.assertEqual(decode_player_record('21 36', body), {'type': 'reset', 'reason': 'map_preparation'})
        with self.assertRaises(ProtocolError):
            decode_player_record('21 36', body[:-1])

    def test_vendor_manifest_tamper_detected(self):
        self.assertEqual(verify_vendor()['filesVerified'], 6)
        with tempfile.TemporaryDirectory() as temp:
            p = Path(temp)
            names = ('aion_effects.py', 'aion_identity_extensions.py', 'aion_location_formats.py', 'inspect_aion_capture.py', 'protocol_contract.json', 'pipeline.pseudo')
            entries = []
            for name in names:
                (p / name).write_bytes(b'fixture')
                entries.append({'file': name, 'sha256': hashlib.sha256(b'fixture').hexdigest()})
            (p / 'manifest.json').write_text(json.dumps({'schemaVersion': 1, 'upstreamContract': '1.5.0', 'files': entries}))
            self.assertEqual(verify_vendor(p)['filesVerified'], 6)
            (p / 'aion_effects.py').write_bytes(b'changed')
            with self.assertRaises(ProtocolError):
                verify_vendor(p)
if __name__ == '__main__':
    unittest.main()
