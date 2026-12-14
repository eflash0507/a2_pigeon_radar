"""Synthetic decoded events through the service. No network or local game needed."""
import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from radar_service import RadarService, packaged_service


def character(entity, name='Ely', faction=1, kind='upsert'):
    return {'type': kind, 'entityId': entity, 'name': name, 'classCode': 1,
            'classKey': 'cleric', 'factionCode': faction}


def effects(*pairs):
    records = [{'actor_entity_id_raw': a, 'target_entity_id_raw': b} for a, b in pairs]
    return {'decode_status': 'decoded', 'event_type': 'direct_effect_records',
            'fields': {'records': records}}


class PvpHistoryTest(unittest.TestCase):
    def setUp(self):
        self.now = 0
        self.history = []
        self.decoder = Mock()
        self.sound = Mock()
        self.service = RadarService(self.emit, pvp_decoder=self.decoder, play_sound=self.sound,
                                    monotonic=lambda: self.now)
        decode = patch('radar_service.decode_player_record')
        self.decode = decode.start()
        self.addCleanup(decode.stop)
        self.event(character(1, 'Moi', 2, 'self'))
        self.event(character(2))

    def emit(self, message):
        if message['type'] == 'pvp_history':
            self.history.append(message['entries'])

    def event(self, event, flow='a'):
        self.decode.return_value = event
        self.service._record(flow, '00 00', b'', 1000 + self.now)

    def hit(self, *pairs, flow='a'):
        self.decoder.return_value = effects(*pairs)
        self.decode.return_value = None
        self.service._record(flow, '04 38', b'', 1000 + self.now)

    def hp(self, entity, hp, flow='a'):
        self.event({'type': 'health', 'entityId': entity, 'changes': {'hp': hp}}, flow)

    def outcomes(self):
        return [r['outcome'] for r in self.history[-1]]

    def test_packaged_history_is_independent_of_position_launcher(self):
        service = packaged_service(self.emit)
        self.addCleanup(service.close)
        self.assertIsNotNone(service._pvp)
        self.assertIsNone(service._distance_observer)
        self.assertIsNone(service._pvp._decode('00 00', b''))
        self.assertNotEqual(service._pvp._decode('04 38', b'')['decode_status'], 'decoded')

    def test_only_direct_identified_current_ely(self):
        self.event(character(3, 'Ally', 2))
        self.event(character(4, 'Other'), 'b')
        self.hit((1, 1), (2, 3), (3, 1), (1, 4), (5, 1), (True, 2))
        self.hit((1, 4), flow='b')
        self.hp(2, 0)
        self.assertEqual(self.history, [])
        self.hit((2, 1))
        self.assertEqual(self.outcomes(), ['ongoing'])
        self.assertTrue(self.history[0][0]['incoming'])

    def test_first_card_and_direction_stay_frozen(self):
        observer = Mock()
        sample = {'approximateMeters': 12, 'altitude': {'above': True}}
        observer.enrich.side_effect = lambda rows: [dict(row, distance=sample) for row in rows]
        self.service._distance_observer = observer
        self.hp(2, 40)
        self.sound.reset_mock()
        self.hit((1, 2), (1, 2), (2, 1))
        sample['approximateMeters'] = 27
        self.hp(2, 1)
        self.hit((2, 1))
        self.assertEqual(len(self.history), 1)
        self.hp(2, 0)
        self.hp(2, 0)
        self.hp(2, 50)
        self.assertEqual(len(self.history), 2)
        first = self.history[0][0]
        self.assertEqual(first['outcome'], 'ongoing')
        self.assertFalse(first['incoming'])
        self.assertEqual(first['startedAt'], 1000)
        self.assertEqual(first['opponent']['health']['hp'], '40')
        self.assertEqual(first['opponent']['distance']['approximateMeters'], 12)
        self.assertEqual(self.history[-1][0], dict(first, outcome='opponentZero'))
        self.sound.assert_not_called()

    def test_expiry_runs_on_idle_and_restarts_at_last_exchange(self):
        self.hit((2, 1))
        for self.now in (179, 358):
            self.hit((1, 2))
        self.now = 537.99
        self.hp(2, 1)
        self.assertEqual(len(self.history), 1)
        self.service._pvp.tick(538)
        self.assertEqual(self.outcomes(), ['unfinished'])

    def test_expiry_precedes_zero_or_new_exchange_at_boundary(self):
        self.hit((1, 2))
        self.now = 180
        self.hp(1, 0)
        self.assertEqual(self.outcomes(), ['unfinished'])
        self.now = 181
        self.hit((2, 1))
        self.now = 361
        self.hit((2, 1))
        self.assertEqual(self.outcomes(), ['ongoing', 'unfinished', 'unfinished'])

    def test_two_opponents_suspended_and_own_zero(self):
        self.event(character(3, 'Other'))
        self.hit((1, 2), (3, 1))
        self.event({'type': 'remove', 'entityId': 2})
        self.event(character(2))
        self.hp(2, 0)
        self.hp(1, None)
        self.assertEqual(len(self.history), 1)
        self.hp(1, 0)
        self.assertEqual(self.outcomes(), ['ownZero', 'unfinished'])

    def test_reappearance_requires_another_direct_exchange(self):
        self.hit((2, 1))
        self.event({'type': 'remove', 'entityId': 2})
        self.event(character(2))
        self.hit((1, 2))
        self.hp(2, 0)
        self.assertEqual(self.outcomes(), ['opponentZero'])
        self.assertEqual(self.history[-1][0]['opponent']['lastAppearanceSequence'], 1)

    def test_first_zero_only_no_percentage_inference(self):
        self.hit((1, 2))
        self.event({'type': 'health', 'entityId': 2, 'changes': {'hp': 1, 'hpMax': 100000}})
        self.event({'type': 'activity', 'entityId': 2, 'changes': {'inCombat': False}})
        self.event({'type': 'health', 'entityId': 2, 'changes': {'hpMax': 0}})
        self.assertEqual(self.outcomes(), ['ongoing'])
        self.hp(2, 0)
        self.hp(1, 0)
        self.assertEqual(self.outcomes(), ['opponentZero'])

    def test_reused_entity_character_and_zone_do_not_leak(self):
        self.hit((1, 2))
        self.event(character(2, 'Another'))
        self.hit((1, 2))
        self.event(character(1, 'New', 2, 'self'))
        self.hit((2, 1))
        self.event({'type': 'reset', 'reason': 'map_preparation'})
        self.hit((1, 2))
        self.assertEqual(self.outcomes(), ['unfinished'] * 3)
        self.assertEqual([r['ownName'] for r in self.history[-1]], ['New', 'Moi', 'Moi'])

    def test_flow_reset_and_stop_leave_previous_entries_visible(self):
        self.hit((2, 1))
        self.event(character(1, 'Alt', 2, 'self'), 'b')
        self.event(character(2), 'b')
        self.hit((2, 1), flow='b')
        self.service._reset('a', 'tcp_fin')
        self.assertEqual(self.outcomes(), ['ongoing', 'unfinished'])
        self.service.stop()
        self.assertEqual(self.outcomes(), ['unfinished', 'unfinished'])

    def test_bounded_and_newest_first(self):
        for self.now in range(51):
            self.hit((1, 2))
            self.hp(2, 0)
            self.hp(2, 100)
        self.assertEqual([r['startedAt'] for r in self.history[-1]], list(range(1050, 1000, -1)))
        self.assertEqual(len({r['id'] for r in self.history[-1]}), 50)

    def test_partial_or_failing_decoder_is_isolated(self):
        self.decoder.side_effect = [dict(effects((1, 2)), decode_status='partial'),
                                    ValueError('bad effect'), None, effects((1, 2))]
        for _ in range(4):
            self.hit((1, 2))
        self.assertTrue(self.service.roster.contains('a', 2))
        self.assertEqual(len(self.history), 1)
        self.assertEqual(self.outcomes(), ['ongoing'])
