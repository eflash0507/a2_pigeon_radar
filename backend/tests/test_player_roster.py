import unittest

from backend.player_roster import Roster, RosterLimitError
from backend.player_appearance import empty_appearance


def player(eid=1, name='Mortaldance', faction=1):
    return {
        'type': 'upsert', 'entityId': eid, 'name': name,
        'factionCode': faction, 'classCode': 22, 'classKey': 'elementalist',
    }


class PlayerRosterTests(unittest.TestCase):
    def test_appearance_is_copied_on_input_and_output_and_replaced(self):
        roster = Roster()
        value = empty_appearance()
        value.update(cp=100, buffCount=0, position={'x': 1.0, 'y': 2.0, 'z': 3.0})
        roster.apply('a', {**player(), 'appearance': value})
        value['cp'] = 999
        value['position']['x'] = 999.0
        first = roster.snapshot()
        self.assertEqual(first[0]['appearance']['cp'], 100)
        self.assertEqual(first[0]['appearance']['position']['x'], 1.0)
        first[0]['appearance']['position']['x'] = -5.0
        self.assertEqual(roster.snapshot()[0]['appearance']['position']['x'], 1.0)
        roster.apply('a', {**player(), 'appearance': empty_appearance()})
        self.assertEqual(roster.snapshot()[0]['appearance'], empty_appearance())
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 2)
        roster.apply('a', player())  # An older producer cannot inherit previous attributes.
        self.assertNotIn('appearance', roster.snapshot()[0])
        roster.apply('a', {'type': 'remove', 'entityId': 1})
        self.assertEqual(roster.snapshot(), [])

    def test_invalid_appearance_does_not_consume_order_or_replace_contact(self):
        roster = Roster()
        roster.apply('a', player())
        before = roster.snapshot()
        for invalid in ({}, {'cp': 5}, {**empty_appearance(), 'buffCount': 129},
                        {**empty_appearance(), 'hp': 123},
                        {**empty_appearance(), 'position': {'x': float('nan'), 'y': 0, 'z': 0}}):
            with self.assertRaises(ValueError):
                roster.apply('a', {**player(), 'appearance': invalid})
            self.assertEqual(roster.snapshot(), before)

    def test_contains_is_flow_scoped_and_never_creates_context(self):
        roster = Roster(max_flows=1)
        self.assertFalse(roster.contains('unseen', 7))
        self.assertEqual(roster.snapshot(), [])
        roster.apply('actual', {'type': 'self', 'entityId': 7})
        self.assertFalse(roster.contains('actual', 7))
        roster.apply('actual', player(8))
        self.assertTrue(roster.contains('actual', 8))
        self.assertFalse(roster.contains('unseen', 8))
        roster.apply('actual', {'type': 'remove', 'entityId': 8})
        self.assertFalse(roster.contains('actual', 8))
        roster.apply('actual', player(8))
        roster.reset('actual')
        self.assertFalse(roster.contains('actual', 8))
        for flow, entity in [('', 1), ('a', True), ('a', 0), ('a', 0x100000000)]:
            with self.assertRaises(ValueError):
                roster.contains(flow, entity)

    def test_upsert_duplicate_update_remove_unknown_and_reappearance(self):
        roster = Roster()
        self.assertEqual(roster.snapshot(), [])
        self.assertFalse(roster.apply('a', {'type': 'remove', 'entityId': 1}))
        self.assertTrue(roster.apply('a', player()))
        first = roster.snapshot()[0]
        self.assertEqual(first['lastAppearanceSequence'], 1)

        self.assertTrue(roster.apply('a', player()))
        repeated = roster.snapshot()
        self.assertEqual(len(repeated), 1)
        self.assertEqual(repeated[0]['key'], first['key'])
        self.assertEqual(repeated[0]['lastAppearanceSequence'], 2)
        self.assertTrue(roster.apply('a', player(name='Новый')))
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 3)

        snapshot = roster.snapshot()
        snapshot[0]['name'] = 'tampered'
        snapshot[0]['lastAppearanceSequence'] = -1
        self.assertEqual(roster.snapshot()[0]['name'], 'Новый')
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 3)
        self.assertTrue(roster.apply('a', {'type': 'remove', 'entityId': 1}))
        self.assertEqual(roster.snapshot(), [])
        self.assertTrue(roster.apply('a', player()))
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 4)

    def test_self_exclusion_before_after_and_changed_self(self):
        roster = Roster()
        roster.apply('a', player())
        roster.apply('a', player(2))
        self.assertTrue(roster.apply('a', {'type': 'self', 'entityId': 1}))
        self.assertFalse(roster.apply('a', player()))
        self.assertEqual([x['entityId'] for x in roster.snapshot()], [2])
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 2)
        self.assertTrue(roster.apply('a', {'type': 'self', 'entityId': 3}))
        self.assertEqual(roster.snapshot(), [])
        self.assertFalse(roster.apply('a', player(3)))
        roster.apply('a', player(4))
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 3)

    def test_scope_and_epoch_reset_and_clear(self):
        roster = Roster()
        roster.apply('a', player())
        roster.apply('b', player())
        self.assertEqual(len(roster.snapshot()), 2)
        key = roster.snapshot()[0]['key']
        self.assertTrue(roster.apply('a', {'type': 'reset'}))
        self.assertEqual(len(roster.snapshot()), 1)
        roster.apply('a', player())
        self.assertNotEqual(key, roster.snapshot()[0]['key'])
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 3)
        self.assertEqual(roster.snapshot()[1]['lastAppearanceSequence'], 2)
        self.assertTrue(roster.clear())
        self.assertFalse(roster.clear())
        self.assertEqual(roster.snapshot(), [])
        roster.apply('a', player())
        self.assertNotEqual(key, roster.snapshot()[0]['key'])
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 4)

    def test_sequence_is_global_and_independent_of_flow_and_entity_sort(self):
        roster = Roster()
        roster.apply('z', player(50))
        roster.apply('a', player(99))
        roster.apply('z', player(4))
        contacts = roster.snapshot()
        self.assertEqual([x['entityId'] for x in contacts], [99, 4, 50])
        self.assertEqual([x['lastAppearanceSequence'] for x in contacts], [2, 3, 1])
        latest = sorted(contacts, key=lambda x: x['lastAppearanceSequence'], reverse=True)
        self.assertEqual([x['entityId'] for x in latest], [4, 99, 50])

    def test_latest_snapshot_preserves_multiple_unseen_appearances(self):
        roster = Roster()
        roster.apply('a', player(9))
        earlier = roster.snapshot()
        # No snapshot is read between these records, as with JSONL coalescence.
        roster.apply('a', player(2))
        roster.apply('a', player(7))
        roster.apply('a', player(9))
        latest = sorted(
            roster.snapshot(), key=lambda x: x['lastAppearanceSequence'], reverse=True,
        )
        self.assertEqual([x['entityId'] for x in latest], [9, 7, 2])
        self.assertEqual([x['lastAppearanceSequence'] for x in latest], [4, 3, 2])
        self.assertEqual(earlier[0]['lastAppearanceSequence'], 1)
        self.assertEqual(latest[0]['key'], earlier[0]['key'])

    def test_visual_cap_does_not_evict_contacts_or_unknown_factions(self):
        roster = Roster()
        for entity in range(1, 25):
            roster.apply('a', player(entity, faction=1 if entity <= 12 else 2))
        roster.apply('a', player(25, faction=99))
        contacts = roster.snapshot()
        self.assertEqual(len(contacts), 25)
        self.assertEqual([x['entityId'] for x in contacts], list(range(1, 26)))
        self.assertEqual([x['lastAppearanceSequence'] for x in contacts], list(range(1, 26)))
        self.assertEqual(contacts[-1]['factionCode'], 99)
        roster.apply('a', {'type': 'remove', 'entityId': 12})
        self.assertIn(1, [x['entityId'] for x in roster.snapshot()])

    def test_bounds_raise_without_silent_eviction_or_sequence_consumption(self):
        roster = Roster(max_contacts=1)
        roster.apply('a', player())
        before = roster.snapshot()
        with self.assertRaises(RosterLimitError):
            roster.apply('b', player(2))
        self.assertEqual(roster.snapshot(), before)
        roster.apply('a', player())
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 2)

        roster = Roster(max_flows=1)
        roster.apply('a', {'type': 'self', 'entityId': 1})
        with self.assertRaises(RosterLimitError):
            roster.apply('b', {'type': 'self', 'entityId': 2})
        roster.apply('a', player(3))
        self.assertEqual(roster.snapshot()[0]['lastAppearanceSequence'], 1)


if __name__ == '__main__':
    unittest.main()
