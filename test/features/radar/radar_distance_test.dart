import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_distance.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show testPlayer;

Map<String, Object?> distanceFields({double at = 1000}) => {
  'approximateMeters': 23.4,
  'ownAgeSeconds': 0.1,
  'contactAgeSeconds': 0.3,
  'state': 'recent',
  'observedAt': at,
  'ownSource': '2A 38',
  'contactSource': '1B 37',
};

void main() {
  test('Z expires independently of visual XY without another message', () {
    for (final direction in ['up', 'down']) {
      final raw = {
        ...distanceFields(),
        'ownSource': 'XY minicarte',
        'altitude': {'direction': direction, 'expiresAt': 1000.5},
      };
      final distance = RadarDistance.fromJson(raw);
      expect(distance.viewAt(999).above, isNull);
      expect(distance.viewAt(1000.49).above, direction == 'up');
      expect(distance.viewAt(1000.5).above, isNull);
      expect(distance.viewAt(1000.5).meters, 23.4);
      expect(distance.viewAt(1000.5).old, isFalse);
      final old = RadarDistance.fromJson({...raw, 'state': 'old'});
      expect(old.viewAt(1000).above, isNull);
    }
  });

  test('optional altitude cannot invalidate a usable distance', () {
    expect(RadarDistance.fromJson(distanceFields()).viewAt(1000).above, isNull);
    for (final height in <Object?>[
      null,
      false,
      'up',
      {},
      {'direction': 'down'},
      {'direction': 'unknown', 'expiresAt': 1001},
      {'direction': 'up', 'expiresAt': '1001'},
      {'direction': 'up', 'expiresAt': double.nan},
      {'direction': 'up', 'expiresAt': 1000},
      {'direction': 'down', 'expiresAt': 1002.01},
      {'direction': 'up', 'expiresAt': 1001, 'unexpected': true},
    ]) {
      final view = RadarDistance.fromJson({
        ...distanceFields(),
        'altitude': height,
      }).viewAt(1000);
      expect(view.above, isNull);
      expect(view.meters, 23.4);
    }
  });

  test(
    'distance is optional and cannot change player identity or ordering',
    () {
      final old = RadarContact.fromJson(testPlayer());
      expect(old.distance, isNull);
      final raw = distanceFields();
      final added = RadarContact.fromJson({...testPlayer(), 'distance': raw});
      raw['approximateMeters'] = 999;
      expect(added.distance!.approximateMeters, 23.4);
      expect(added.key, old.key);
      expect(added.name, old.name);
      expect(added.lastAppearanceSequence, old.lastAppearanceSequence);
    },
  );

  test('malformed diagnostic never rejects a valid player', () {
    for (final value in <Object?>[
      null,
      true,
      [],
      {},
      {...distanceFields(), 'state': 'live'},
      {...distanceFields(), 'extra': true},
      {...distanceFields(), 'approximateMeters': double.nan},
      {...distanceFields(), 'approximateMeters': double.infinity},
      {...distanceFields(), 'approximateMeters': -1},
      {...distanceFields(), 'approximateMeters': '23'},
      {...distanceFields(), 'ownAgeSeconds': null},
      {...distanceFields(), 'ownAgeSeconds': -0.1},
      {...distanceFields(), 'contactAgeSeconds': true},
      {...distanceFields(), 'observedAt': null},
      {...distanceFields(), 'observedAt': double.infinity},
      {...distanceFields(), 'ownSource': 2},
      {...distanceFields(), 'contactSource': 'x' * 33},
      {...distanceFields(), 'state': 'missing'},
    ]) {
      final parsed = RadarContact.fromJson({
        ...testPlayer(),
        'distance': value,
      });
      expect(parsed.distance, isNotNull);
      expect(parsed.distance!.viewAt(1000).meters, isNull);
      expect(parsed.key, testPlayer()['key']);
    }
  });

  test('age grows and becomes old at exactly two seconds', () {
    final distance = RadarDistance.fromJson(distanceFields());
    expect(distance.viewAt(1000).meters, 23.4);
    expect(distance.viewAt(1001.69).old, isFalse);
    final old = distance.viewAt(1001.7);
    expect(old.old, isTrue);
    expect(old.ownAge, closeTo(1.8, .000001));
    expect(old.contactAge, closeTo(2, .000001));
  });

  test(
    'frozen feed expires after three seconds and future timestamps fail',
    () {
      final distance = RadarDistance.fromJson(distanceFields());
      expect(distance.viewAt(1003).meters, 23.4);
      expect(distance.viewAt(1003.001).meters, isNull);
      expect(distance.viewAt(1003.001).expired, isTrue);
      expect(distance.viewAt(999.99).meters, isNull);
      expect(distance.viewAt(double.nan).meters, isNull);
      final newer = RadarDistance.fromJson(distanceFields(at: 1004));
      expect(newer.viewAt(1004).meters, 23.4);
      expect(newer.viewAt(1004).old, isFalse);
    },
  );

  test('zero is a distance while missing and invalid remain unknown', () {
    final zero = RadarDistance.fromJson({
      ...distanceFields(),
      'approximateMeters': 0,
    });
    expect(zero.viewAt(1000).meters, 0);
    for (final state in ['missing', 'invalid']) {
      final value = RadarDistance.fromJson({
        ...distanceFields(),
        'state': state,
        'approximateMeters': null,
        'ownAgeSeconds': null,
        'contactAgeSeconds': null,
      });
      expect(value.viewAt(1000).meters, isNull);
    }
    final old = RadarDistance.fromJson({...distanceFields(), 'state': 'old'});
    expect(old.viewAt(1000).old, isTrue);
  });
}
