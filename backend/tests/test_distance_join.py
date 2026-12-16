"""Exercise the actual badge join without a reader, screen or live session."""
from pathlib import Path
import unittest

from backend.prototypes.contact_distance_delta_002.shared_service import SharedDistanceObserver, contact_key


class DistanceJoinTests(unittest.TestCase):
    def setUp(self):
        self.obs = SharedDistanceObserver(None, Path.cwd() / 'unused.json', dependencies=object())
        self.player = dict(key='main#1/20', lastAppearanceSequence=2)
        self.row = dict(key='poc#2/20', lastAppearanceSequence=7, state='old',
                        approximateMeters=58.9, ownAgeSeconds=.5, contactAgeSeconds=2.,
                        ownSource='XY minicarte', contactSource='29 37')
        self.at = 1797429900.123456
        self.obs._document = dict(running=True, observedAt=self.at + 3, contacts=[self.row])
        self.main = self.obs._main_receipts.items
        self.other = self.obs._poc_receipts
        self.main[contact_key(self.player)] = ('flow', self.at, 'digest')
        self.other[contact_key(self.row)] = ('flow', self.at, 'digest')

    def badge(self):
        return self.obs.enrich([self.player])[0]['distance']

    def test_microsecond_skew_preserves_exact_values_and_ages(self):
        for us in (0, 1, -1, 10000, -10000):
            with self.subTest(us=us):
                self.other[contact_key(self.row)] = ('flow', self.at + us / 1e6, 'digest')
                distance = self.badge()
                self.assertEqual(distance['observedAt'], self.obs._document['observedAt'])
                for field in ('state', 'approximateMeters', 'ownAgeSeconds', 'contactAgeSeconds',
                              'ownSource', 'contactSource'):
                    self.assertEqual(distance[field], self.row[field])

    def test_rejects_outside_window_or_different_appearance(self):
        for proof in [('flow', self.at + .010001, 'digest'), ('flow', self.at - .010001, 'digest'),
                      ('other', self.at, 'digest'), ('flow', self.at, 'other'),
                      ('flow', float('nan'), 'digest')]:
            with self.subTest(proof=proof):
                self.other[contact_key(self.row)] = proof
                self.assertEqual(self.badge()['state'], 'missing')

    def test_ambiguous_either_side_fails_closed_even_with_exact_candidate(self):
        duplicate = dict(self.player, key='main#2/20')
        self.main[contact_key(duplicate)] = ('flow', self.at + .001, 'digest')
        rows = self.obs.enrich([self.player, duplicate])
        self.assertTrue(all(r['distance']['state'] == 'missing' for r in rows))
        second = dict(self.row, key='poc#3/20')
        self.other[contact_key(second)] = ('flow', self.at + .001, 'digest')
        self.obs._document['contacts'].append(second)
        self.assertEqual(self.badge()['state'], 'missing')

    def test_reappearance_on_one_side_cannot_reuse_previous_match(self):
        self.assertEqual(self.badge()['approximateMeters'], 58.9)
        self.player['lastAppearanceSequence'] += 1
        self.obs._main_receipts.items[contact_key(self.player)] = ('flow', self.at + .005, 'digest')
        self.assertEqual(self.badge()['state'], 'missing')
        self.other.clear()
        self.row.update(lastAppearanceSequence=8, approximateMeters=12.4, ownSource='2A 38')
        self.other[contact_key(self.row)] = ('flow', self.at + .006, 'digest')
        self.assertEqual(self.badge()['approximateMeters'], 12.4)
        self.other.clear()
        self.row['lastAppearanceSequence'] += 1
        self.other[contact_key(self.row)] = ('flow', self.at + .007, 'digest')
        self.assertEqual(self.badge()['state'], 'missing')

    def test_reset_and_stopped_session(self):
        self.assertEqual(self.badge()['approximateMeters'], 58.9)
        self.obs._main_receipts.reset('main#1')
        self.assertEqual(self.badge()['state'], 'missing')
        self.player['key'] = 'main#4/20'
        self.obs._main_receipts.items[contact_key(self.player)] = ('flow', self.at + .002, 'digest')
        self.assertEqual(self.badge()['state'], 'missing')
        self.obs._document['running'] = False
        self.assertEqual(self.badge()['state'], 'missing')
