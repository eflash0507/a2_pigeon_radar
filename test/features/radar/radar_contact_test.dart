import 'package:a2_ef_radar/features/radar/domain/models/radar_appearance.dart';
import 'package:a2_ef_radar/features/radar/domain/models/radar_contact.dart';
import 'package:flutter_test/flutter_test.dart';

import 'radar_repository_test.dart' show testPlayer;

Map<String, Object?> appearanceFields() => {
  'hp': '26811',
  'hpMax': '24991',
  'hpPercent': 100 * 26811 / 24991,
  'cp': 235422,
  'gs': 3428,
  'pvpRankCode': 3,
  'buffCount': 20,
  'level': 45,
  'conquerorLevel': 7,
  'guildName': 'Guilde témoin',
  'position': {'x': 12.5, 'y': -4.25, 'z': 0.0},
};

void main() {
  test(
    'health is optional, immutable and separate from appearance and activity',
    () {
      expect(RadarContact.fromJson(testPlayer()).health, isNull);
      final health = <String, Object?>{
        'hp': '250',
        'hpMax': '1000',
        'hpPercent': 25,
      };
      final json = <String, Object?>{
        ...testPlayer(),
        'appearance': appearanceFields(),
        'activity': {'inCombat': true, 'isFlying': false},
        'health': health,
      };
      final parsed = RadarContact.fromJson(json);
      health['hp'] = '0';
      expect(parsed.health!.hp, '250');
      expect(parsed.health!.hpMax, '1000');
      expect(parsed.health!.hpPercent, 25);
      expect(parsed.appearance!.hp, '26811');
      expect(parsed.activity, (inCombat: true, isFlying: false));
      final unknown = RadarContact.fromJson({
        ...json,
        'health': {'hp': null, 'hpMax': null, 'hpPercent': null},
      });
      expect(unknown.health, isNotNull);
      expect(unknown.health!.hp, isNull);
      expect(unknown.health!.hpMax, isNull);
      expect(unknown.appearance!.hp, '26811');
      for (final invalid in <Object?>[
        null,
        {},
        {'hp': '1'},
        {'hp': '1', 'hpMax': '2', 'hpPercent': 50, 'extra': null},
      ]) {
        expect(
          () => RadarContact.fromJson({...json, 'health': invalid}),
          throwsFormatException,
        );
      }
    },
  );

  test('activity is optional, immutable and separate from appearance', () {
    expect(RadarContact.fromJson(testPlayer()).activity, isNull);
    final activity = <String, Object?>{'inCombat': false, 'isFlying': true};
    final fields = <String, Object?>{
      ...testPlayer(),
      'appearance': {
        ...appearanceFields(),
        'inCombat': true,
        'movementCode': 8,
      },
      'activity': activity,
    };
    final parsed = RadarContact.fromJson(fields);
    activity['inCombat'] = true;
    activity['isFlying'] = false;
    expect(parsed.activity, (inCombat: false, isFlying: true));
    expect(parsed.appearance!.inCombat, isTrue);
    expect(parsed.appearance!.movementCode, 8);
    expect(parsed.appearance!.cp, 235422);

    for (final combat in <bool?>[true, false, null]) {
      for (final flying in <bool?>[true, false, null]) {
        final updated = RadarContact.fromJson({
          ...fields,
          'activity': {'inCombat': combat, 'isFlying': flying},
        });
        expect(updated.activity, (inCombat: combat, isFlying: flying));
        expect(updated.key, parsed.key);
        expect(updated.lastAppearanceSequence, parsed.lastAppearanceSequence);
        expect(updated.appearance!.inCombat, isTrue);
        expect(updated.appearance!.movementCode, 8);
      }
    }
  });

  test(
    'activity requires exactly two nullable boolean fields when present',
    () {
      for (final raw in <Object?>[
        null,
        false,
        [],
        'flying',
        {},
        {'inCombat': true},
        {'isFlying': false},
        {'inCombat': true, 'isFlying': false, 'extra': null},
        for (final value in <Object>[0, 1, 'true', [], {}]) ...[
          {'inCombat': value, 'isFlying': false},
          {'inCombat': true, 'isFlying': value},
        ],
      ]) {
        expect(
          () => RadarContact.fromJson({...testPlayer(), 'activity': raw}),
          throwsFormatException,
          reason: 'Rejected activity: $raw',
        );
      }
    },
  );

  test('appearance states stay optional, typed and independent', () {
    final legacy = RadarAppearance.fromJson(appearanceFields());
    expect(legacy.inCombat, isNull);
    expect(legacy.movementCode, isNull);
    expect(legacy.flyingAtAppearance, isFalse);
    for (final code in [0, 1, 6, 7, 8, 10, 11, 255]) {
      for (final combat in <bool?>[true, false, null]) {
        final parsed = RadarAppearance.fromJson({
          ...appearanceFields(),
          'inCombat': combat,
          'movementCode': code,
        });
        expect(parsed.inCombat, combat);
        expect(parsed.movementCode, code);
        expect(parsed.flyingAtAppearance, code == 7 || code == 8);
      }
    }
    for (final value in <Object?>[0, 1, 'true', [], {}]) {
      expect(
        () => RadarAppearance.fromJson({
          ...appearanceFields(),
          'inCombat': value,
        }),
        throwsFormatException,
      );
    }
    for (final value in <Object?>[-1, 256, true, '8', 8.0]) {
      expect(
        () => RadarAppearance.fromJson({
          ...appearanceFields(),
          'movementCode': value,
        }),
        throwsFormatException,
      );
    }
    final newer = RadarAppearance.fromJson({
      ...appearanceFields(),
      'inCombat': null,
      'movementCode': null,
    });
    expect(newer.inCombat, isNull);
    expect(newer.movementCode, isNull);
  });

  test(
    'legacy contacts need no appearance and a newer unknown replaces data',
    () {
      expect(RadarContact.fromJson(testPlayer()).appearance, isNull);
      final old = RadarContact.fromJson({
        ...testPlayer(),
        'appearance': appearanceFields(),
      });
      final newer = RadarContact.fromJson({
        ...testPlayer(),
        'appearance': {for (final key in appearanceFields().keys) key: null},
      });
      expect(old.appearance!.cp, 235422);
      expect(newer.appearance!.cp, isNull);
      expect(newer.appearance!.buffCount, isNull);
    },
  );

  test('reads exact health and keeps ratios above 100 without clamping', () {
    final fields = appearanceFields();
    final parsed = RadarAppearance.fromJson(fields);
    expect(parsed.hp, '26811');
    expect(parsed.hpPercent, greaterThan(100));
    final large = RadarAppearance.fromJson({
      ...fields,
      'hp': '9223372036854775807',
      'hpMax': '9223372036854775807',
      'hpPercent': 100,
      'cp': 0x7fffffffffffffff,
    });
    expect(large.hp, '9223372036854775807');
    expect(large.cp, 0x7fffffffffffffff);
    expect(large.hpPercent, 100.0);
  });

  test('distinguishes received zero and empty guild from unknown', () {
    final parsed = RadarAppearance.fromJson({
      ...appearanceFields(),
      'hp': '0',
      'hpPercent': 0,
      'buffCount': 0,
      'cp': 0,
      'gs': 0,
      'pvpRankCode': 0,
      'guildName': '',
    });
    expect(parsed.hp, '0');
    expect(parsed.hpPercent, 0.0);
    expect(parsed.buffCount, 0);
    expect(parsed.guildName, '');
    expect(parsed.pvpRankCode, 0);
  });

  test(
    'copies position into an immutable value independent from input maps',
    () {
      final fields = appearanceFields();
      final parsed = RadarAppearance.fromJson(fields);
      (fields['position'] as Map)['x'] = 999.0;
      fields['guildName'] = 'Changed';
      expect(parsed.position, (x: 12.5, y: -4.25, z: 0.0));
      expect(parsed.guildName, 'Guilde témoin');
    },
  );

  test('rejects malformed, incomplete or extended snapshot envelopes', () {
    for (final fields in <Object?>[
      [],
      true,
      0,
      'snapshot',
      {},
      appearanceFields()..remove('hp'),
      {...appearanceFields(), 'live': true},
    ]) {
      expect(() => RadarAppearance.fromJson(fields), throwsFormatException);
    }
  });

  test('rejects noncanonical or unsupported health and invalid ratio', () {
    for (final hp in <Object?>[
      42,
      true,
      '',
      '01',
      '-1',
      '+1',
      '1.0',
      '1 ',
      '1\n',
      '9223372036854775808',
      '9' * 100,
    ]) {
      expect(
        () => RadarAppearance.fromJson({...appearanceFields(), 'hp': hp}),
        throwsFormatException,
      );
    }
    for (final ratio in <Object?>[
      -1,
      true,
      '100',
      double.nan,
      double.infinity,
    ]) {
      expect(
        () => RadarAppearance.fromJson({
          ...appearanceFields(),
          'hpPercent': ratio,
        }),
        throwsFormatException,
      );
    }
    for (final maximum in <Object?>['0', null]) {
      expect(
        () =>
            RadarAppearance.fromJson({...appearanceFields(), 'hpMax': maximum}),
        throwsFormatException,
      );
    }
    expect(
      () => RadarAppearance.fromJson({...appearanceFields(), 'hpPercent': 99}),
      throwsFormatException,
    );
    expect(
      () =>
          RadarAppearance.fromJson({...appearanceFields(), 'hpPercent': null}),
      throwsFormatException,
    );
    expect(
      RadarAppearance.fromJson({
        ...appearanceFields(),
        'hp': '0',
        'hpMax': '0',
        'hpPercent': null,
      }).hpPercent,
      isNull,
    );
  });

  test('bounds integer fields, UTF8 guild and finite position', () {
    for (final key in [
      'cp',
      'gs',
      'pvpRankCode',
      'buffCount',
      'level',
      'conquerorLevel',
    ]) {
      for (final invalid in <Object?>[true, '1', 1.0, -1]) {
        expect(
          () => RadarAppearance.fromJson({...appearanceFields(), key: invalid}),
          throwsFormatException,
        );
      }
    }
    for (final fields in [
      {...appearanceFields(), 'buffCount': 129},
      {...appearanceFields(), 'gs': 0x80000000},
      {...appearanceFields(), 'guildName': 'é' * 128},
      {
        ...appearanceFields(),
        'position': {'x': double.nan, 'y': 0, 'z': 0},
      },
      {
        ...appearanceFields(),
        'position': {'x': 0, 'y': 0},
      },
      {
        ...appearanceFields(),
        'position': {'x': 0, 'y': 0, 'z': true},
      },
      {
        ...appearanceFields(),
        'position': {'x': 0, 'y': 0, 'z': 0, 'w': 0},
      },
    ]) {
      expect(() => RadarAppearance.fromJson(fields), throwsFormatException);
    }
  });
}
