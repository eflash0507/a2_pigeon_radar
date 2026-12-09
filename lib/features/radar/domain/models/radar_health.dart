/// Latest health notifications, separate from the appearance snapshot.
class RadarHealth {
  const RadarHealth._({this.hp, this.hpMax, this.hpPercent});

  final String? hp;
  final String? hpMax;
  final double? hpPercent;

  bool get exceedsMaximum =>
      hp != null && hpMax != null && BigInt.parse(hp!) > BigInt.parse(hpMax!);

  static const _keys = {'hp', 'hpMax', 'hpPercent'};
  static final _decimal = RegExp(r'^(0|[1-9][0-9]{0,18})$');
  static final _maximum = BigInt.parse('9223372036854775807');

  factory RadarHealth.fromJson(Object? value) {
    if (value is! Map ||
        value.length != _keys.length ||
        !value.keys.every(_keys.contains)) {
      throw const FormatException('invalid_health');
    }
    final hp = _value(value['hp']);
    final maximum = _value(value['hpMax']);
    final currentNumber = hp == null ? null : BigInt.parse(hp);
    final maximumNumber = maximum == null ? null : BigInt.parse(maximum);
    final canCalculate =
        currentNumber != null &&
        maximumNumber != null &&
        maximumNumber > BigInt.zero &&
        currentNumber <= maximumNumber;
    final ratio = value['hpPercent'];
    if (canCalculate) {
      final expected =
          100.0 * currentNumber.toDouble() / maximumNumber.toDouble();
      if (ratio is! num ||
          !ratio.isFinite ||
          ratio < 0 ||
          ratio > 100 ||
          (ratio - expected).abs() > 1e-9) {
        throw const FormatException('invalid_health_ratio');
      }
    } else if (ratio != null) {
      throw const FormatException('invalid_health_ratio');
    }
    return RadarHealth._(
      hp: hp,
      hpMax: maximum,
      hpPercent: (ratio as num?)?.toDouble(),
    );
  }

  static String? _value(Object? value) {
    if (value == null) return null;
    if (value is! String ||
        _decimal.stringMatch(value) != value ||
        BigInt.parse(value) > _maximum) {
      throw const FormatException('invalid_health_value');
    }
    return value;
  }
}
