import 'package:a2_ef_radar/features/radar/domain/models/radar_health.dart';
import 'package:flutter_test/flutter_test.dart';

Map<String, Object?> healthFields({
  Object? hp = '250',
  Object? maximum = '1000',
  Object? percent = 25,
}) => {'hp': hp, 'hpMax': maximum, 'hpPercent': percent};

void main() {
  test(
    'health preserves exact integer values and validates the received ratio',
    () {
      final json = healthFields();
      final health = RadarHealth.fromJson(json);
      json['hp'] = '0';
      expect(health.hp, '250');
      expect(health.hpMax, '1000');
      expect(health.hpPercent, 25.0);
      expect(health.exceedsMaximum, isFalse);
      final large = RadarHealth.fromJson(
        healthFields(
          hp: '9223372036854775807',
          maximum: '9223372036854775807',
          percent: 100,
        ),
      );
      expect(large.hp, '9223372036854775807');
      expect(large.hpMax, '9223372036854775807');
      expect(large.hpPercent, 100);
      expect(
        RadarHealth.fromJson(healthFields(hp: '0', percent: 0)).hpPercent,
        0,
      );
      expect(
        RadarHealth.fromJson(
          healthFields(hp: '1', maximum: '3', percent: 100 / 3),
        ).hpPercent,
        closeTo(100 / 3, 1e-9),
      );
    },
  );

  test(
    'partial and inconsistent values remain unknown without a percentage',
    () {
      for (final fields in [
        healthFields(hp: null, maximum: null, percent: null),
        healthFields(hp: null, percent: null),
        healthFields(maximum: null, percent: null),
        healthFields(maximum: '0', percent: null),
        healthFields(hp: '1001', percent: null),
        healthFields(hp: '0', maximum: '0', percent: null),
      ]) {
        final result = RadarHealth.fromJson(fields);
        expect(result.hp, fields['hp']);
        expect(result.hpMax, fields['hpMax']);
        expect(result.hpPercent, isNull);
        expect(
          () => RadarHealth.fromJson({...fields, 'hpPercent': 0}),
          throwsFormatException,
        );
      }
      expect(
        RadarHealth.fromJson(
          healthFields(hp: '1001', percent: null),
        ).exceedsMaximum,
        isTrue,
      );
    },
  );

  test(
    'health requires exactly three fields and canonical bounded decimals',
    () {
      for (final value in <Object?>[
        null,
        false,
        1,
        [],
        '250',
        {},
        {'hp': '250', 'hpMax': '1000'},
        {...healthFields(), 'extra': null},
      ]) {
        expect(() => RadarHealth.fromJson(value), throwsFormatException);
      }
      for (final field in ['hp', 'hpMax']) {
        for (final invalid in <Object>[
          false,
          0,
          1.0,
          '',
          '-1',
          '+1',
          '01',
          '1.0',
          '1 ',
          '1\n',
          '9223372036854775808',
          '9' * 100,
        ]) {
          expect(
            () => RadarHealth.fromJson({...healthFields(), field: invalid}),
            throwsFormatException,
          );
        }
      }
    },
  );

  test('health rejects invented, missing and nonfinite percentages', () {
    for (final percent in <Object?>[
      null,
      false,
      '25',
      -1,
      0,
      26,
      101,
      double.nan,
      double.infinity,
      double.negativeInfinity,
    ]) {
      expect(
        () => RadarHealth.fromJson(healthFields(percent: percent)),
        throwsFormatException,
      );
    }
    expect(
      () => RadarHealth.fromJson(healthFields(hp: '0', percent: -1e-10)),
      throwsFormatException,
    );
    expect(
      () => RadarHealth.fromJson(
        healthFields(hp: '1000', percent: 100.0000000001),
      ),
      throwsFormatException,
    );
  });
}
