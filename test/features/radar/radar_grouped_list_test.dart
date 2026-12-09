import 'dart:convert';
import 'dart:io';

import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_state.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show testPlayer;

RadarContact contact(int sequence, {int? faction = 1, String? key}) =>
    RadarContact.fromJson(
      testPlayer(
        key: key ?? 'contact:$sequence',
        faction: faction,
        lastAppearanceSequence: sequence,
      ),
    );

void main() {
  group('RadarGroupedList', () {
    test('raid projects sixteen per faction without changing the roster', () {
      final contacts = [
        for (var index = 1; index <= 18; index++) contact(index),
        for (var index = 101; index <= 120; index++) contact(index, faction: 2),
        contact(1000, faction: null),
        contact(1001, faction: 7),
      ];
      final state = RadarState(players: contacts);
      final original = List<RadarContact>.of(state.players);
      final raid = RadarGroupedList.fromContacts(
        state.players,
        ownFactionCode: 2,
        visibleLimit: 16,
      );
      expect(raid.visibleLimit, 16);
      expect(raid.displayedCount, 32);
      expect(raid.opposingTotal, 18);
      expect(raid.ownTotal, 20);
      expect(raid.opposingPlayers.map((p) => p.lastAppearanceSequence), [
        for (var index = 18; index >= 3; index--) index,
      ]);
      expect(raid.ownPlayers.map((p) => p.lastAppearanceSequence), [
        for (var index = 120; index >= 105; index--) index,
      ]);
      expect(state.players, orderedEquals(original));
      expect(state.count, 40);
      expect(identical(raid.opposingPlayers.first, state.players[17]), isTrue);
      expect(() => raid.opposingPlayers.clear(), throwsUnsupportedError);

      final farm = RadarGroupedList.fromContacts(
        state.players,
        ownFactionCode: 2,
      );
      expect(farm.visibleLimit, 10);
      expect(farm.displayedCount, 20);
      expect(
        farm.opposingPlayers,
        orderedEquals(raid.opposingPlayers.take(10)),
      );
      expect(farm.ownPlayers, orderedEquals(raid.ownPlayers.take(10)));
      expect(farm.opposingTotal, raid.opposingTotal);
      expect(farm.ownTotal, raid.ownTotal);
      expect(state.players, orderedEquals(original));
    });

    test('raid replenishes removals and sorts repeated hidden appearances', () {
      final contacts = [
        for (var index = 1; index <= 18; index++) contact(index),
      ];
      final afterRemoval =
          contacts.where((p) => p.key != 'contact:18').toList();
      final raid = RadarGroupedList.fromContacts(
        afterRemoval,
        ownFactionCode: 2,
        visibleLimit: 16,
      );
      expect(raid.opposingTotal, 17);
      expect(raid.opposingPlayers.map((p) => p.lastAppearanceSequence), [
        for (var index = 17; index >= 2; index--) index,
      ]);
      final afterAppearance = [
        for (final player in afterRemoval)
          if (player.key == 'contact:1')
            contact(50, key: player.key)
          else
            player,
      ];
      final updated = RadarGroupedList.fromContacts(
        afterAppearance,
        ownFactionCode: 2,
        visibleLimit: 16,
      );
      expect(updated.opposingPlayers.first.key, 'contact:1');
      expect(updated.opposingPlayers.last.key, 'contact:3');
      expect(updated.opposingPlayers.map((p) => p.key).toSet(), hasLength(16));
      expect(updated.opposingTotal, 17);
      expect(updated.ownTotal, 0);
      expect(contacts, hasLength(18));
      expect(afterRemoval.last.key, 'contact:17');
    });

    test('display limits accept only the two supported roster projections', () {
      for (final limit in [-1, 0, 9, 11, 14, 15, 17, 2048]) {
        expect(
          () => RadarGroupedList.fromContacts(
            [],
            ownFactionCode: 2,
            visibleLimit: limit,
          ),
          throwsArgumentError,
        );
      }
      for (final limit in [10, 16]) {
        final empty = RadarGroupedList.fromContacts(
          [],
          ownFactionCode: 1,
          visibleLimit: limit,
        );
        expect(empty.visibleLimit, limit);
        expect(empty.displayedCount, 0);
        expect(empty.opposingTotal, 0);
        expect(empty.ownTotal, 0);
      }
    });

    test(
      'should project the final contacts of all six recorded capture replays',
      () {
        final report =
            jsonDecode(
                  File(
                    'test/fixtures/capture_roster_snapshots.json',
                  ).readAsStringSync(),
                )
                as Map<String, dynamic>;
        expect(report['passed'], isTrue);
        final cases = report['cases'] as List<dynamic>;
        expect(cases, hasLength(6));
        final displayedCounts = <int>[];
        for (var index = 0; index < cases.length; index++) {
          final streams =
              (cases[index] as Map<String, dynamic>)['actual']
                  as Map<String, dynamic>;
          final contacts = <RadarContact>[];
          for (final stream in streams.entries) {
            final values =
                (stream.value as Map<String, dynamic>)['final_contacts']
                    as List<dynamic>;
            for (final value in values) {
              final fields = Map<String, Object?>.from(value as Map);
              contacts.add(
                RadarContact.fromJson({
                  ...fields,
                  'key': '${stream.key}:${fields['entityId']}',
                }),
              );
            }
          }
          final groups = RadarGroupedList.fromContacts(
            contacts,
            ownFactionCode: 2,
          );
          displayedCounts.add(groups.displayedCount);
          expect(
            groups.opposingTotal,
            contacts.where((player) => player.factionCode == 1).length,
          );
          expect(
            groups.ownTotal,
            contacts.where((player) => player.factionCode == 2).length,
          );
          if (index == 3) {
            expect(groups.opposingPlayers.single.name, 'Эли 01');
            expect(groups.opposingPlayers.single.lastAppearanceSequence, 1);
            expect(
              groups.ownPlayers.map((player) => player.lastAppearanceSequence),
              [10, 9, 7, 6, 5, 4, 3, 2],
            );
          }
        }
        expect(displayedCounts, [0, 0, 1, 9, 0, 0]);
        expect(displayedCounts.reduce((a, b) => a + b), 10);
      },
    );

    test(
      'should cap both factions at ten and retain the full input roster',
      () {
        final contacts = [
          for (var index = 1; index <= 12; index++) contact(index),
          for (var index = 101; index <= 112; index++)
            contact(index, faction: 2),
          contact(1000, faction: null),
          contact(1001, faction: 7),
        ];
        final state = RadarState(players: contacts);
        final groups = RadarGroupedList.fromContacts(
          state.players,
          ownFactionCode: 2,
        );
        expect(groups.opposingPlayers.map((p) => p.lastAppearanceSequence), [
          12,
          11,
          10,
          9,
          8,
          7,
          6,
          5,
          4,
          3,
        ]);
        expect(groups.ownPlayers.map((p) => p.lastAppearanceSequence), [
          112,
          111,
          110,
          109,
          108,
          107,
          106,
          105,
          104,
          103,
        ]);
        expect(groups.displayedCount, 20);
        expect(groups.opposingTotal, 12);
        expect(groups.ownTotal, 12);
        expect(state.count, 26);
        expect(state.players.first.lastAppearanceSequence, 1);
        expect(() => groups.opposingPlayers.clear(), throwsUnsupportedError);
        expect(() => groups.ownPlayers.clear(), throwsUnsupportedError);
      },
    );

    test('should not transfer the unused quota of the other faction', () {
      final groups = RadarGroupedList.fromContacts([
        for (var index = 1; index <= 30; index++) contact(index),
      ], ownFactionCode: 2);
      expect(groups.displayedCount, 10);
      expect(groups.opposingTotal, 30);
      expect(groups.ownTotal, 0);
      expect(groups.ownPlayers, isEmpty);
      expect(groups.opposingPlayers.first.lastAppearanceSequence, 30);
    });

    test(
      'should order coalesced arrivals by sequence instead of snapshot order',
      () {
        final contacts = [
          contact(7, key: 'first'),
          contact(11, key: 'second'),
          contact(1, key: 'old'),
          contact(18, key: 'latest'),
        ];
        final groups = RadarGroupedList.fromContacts(
          contacts,
          ownFactionCode: 2,
        );
        expect(groups.opposingPlayers.map((p) => p.key), [
          'latest',
          'second',
          'first',
          'old',
        ]);
        final reorderedSnapshot = RadarGroupedList.fromContacts(
          contacts.reversed.toList(),
          ownFactionCode: 2,
        );
        expect(
          reorderedSnapshot.opposingPlayers,
          orderedEquals(groups.opposingPlayers),
        );
      },
    );

    test(
      'should bring a repeated hidden appearance to the front without a duplicate',
      () {
        final before = [
          for (var index = 1; index <= 12; index++) contact(index),
        ];
        final after = [
          for (final player in before)
            if (player.key == 'contact:1')
              contact(50, key: player.key)
            else
              player,
        ];
        final groups = RadarGroupedList.fromContacts(after, ownFactionCode: 2);
        expect(groups.opposingPlayers.map((p) => p.key), [
          'contact:1',
          'contact:12',
          'contact:11',
          'contact:10',
          'contact:9',
          'contact:8',
          'contact:7',
          'contact:6',
          'contact:5',
          'contact:4',
        ]);
        expect(
          groups.opposingPlayers.where((p) => p.key == 'contact:1'),
          hasLength(1),
        );
        expect(after, hasLength(12));
        expect(groups.opposingTotal, 12);
      },
    );

    test(
      'should fill a removed row from hidden contacts and accept a later reappearance',
      () {
        final remaining = [
          for (var index = 1; index <= 11; index++) contact(index),
        ];
        final groups = RadarGroupedList.fromContacts(
          remaining,
          ownFactionCode: 2,
        );
        expect(groups.opposingPlayers.map((p) => p.lastAppearanceSequence), [
          11,
          10,
          9,
          8,
          7,
          6,
          5,
          4,
          3,
          2,
        ]);
        final reappeared = RadarGroupedList.fromContacts([
          ...remaining,
          contact(30, key: 'contact:12'),
        ], ownFactionCode: 2);
        expect(reappeared.opposingPlayers.first.key, 'contact:12');
        expect(reappeared.opposingPlayers.last.key, 'contact:3');
        expect(groups.opposingTotal, 11);
        expect(reappeared.opposingTotal, 12);
        final reset = RadarGroupedList.fromContacts([], ownFactionCode: 2);
        expect(reset.displayedCount, 0);
        expect(reset.opposingTotal, 0);
        expect(reset.ownTotal, 0);
      },
    );

    test('should invert the two groups only through declared own faction', () {
      final contacts = [
        contact(1),
        contact(2, faction: 2),
        contact(3, faction: null),
      ];
      final asmodian = RadarGroupedList.fromContacts(
        contacts,
        ownFactionCode: 2,
      );
      final elyos = RadarGroupedList.fromContacts(contacts, ownFactionCode: 1);
      expect(elyos.opposingPlayers, asmodian.ownPlayers);
      expect(elyos.ownPlayers, asmodian.opposingPlayers);
      expect(elyos.opposingTotal, asmodian.ownTotal);
      expect(elyos.ownTotal, asmodian.opposingTotal);
      expect(elyos.opposingFactionCode, 2);
      expect(elyos.displayedCount, 2);
      expect(contacts.last.factionCode, isNull);
    });

    test(
      'should leave unknown factions unclassified and reject invalid own context',
      () {
        final contacts = [
          contact(1, faction: null),
          contact(2, faction: 0),
          contact(3, faction: 3),
        ];
        final groups = RadarGroupedList.fromContacts(
          contacts,
          ownFactionCode: 2,
        );
        expect(groups.displayedCount, 0);
        expect(groups.opposingTotal, 0);
        expect(groups.ownTotal, 0);
        for (final invalid in [0, -1, 3]) {
          expect(
            () => RadarGroupedList.fromContacts(
              contacts,
              ownFactionCode: invalid,
            ),
            throwsArgumentError,
          );
        }
      },
    );

    test(
      'should keep order unchanged when appearance metadata does not change',
      () {
        final contacts = [contact(20), contact(30), contact(10)];
        final before = RadarGroupedList.fromContacts(
          contacts,
          ownFactionCode: 2,
        );
        final sameMetadata = RadarGroupedList.fromContacts([
          contacts[2],
          contacts[0],
          contacts[1],
        ], ownFactionCode: 2);
        expect(
          sameMetadata.opposingPlayers,
          orderedEquals(before.opposingPlayers),
        );
      },
    );

    test('should count all tracked contacts without lifting the row cap', () {
      final groups = RadarGroupedList.fromContacts([
        for (var index = 1; index <= 2048; index++) contact(index),
      ], ownFactionCode: 2);
      expect(groups.opposingTotal, 2048);
      expect(groups.ownTotal, 0);
      expect(groups.opposingPlayers, hasLength(10));
      expect(groups.opposingPlayers.first.lastAppearanceSequence, 2048);
      expect(groups.opposingPlayers.last.lastAppearanceSequence, 2039);
    });
  });
}
