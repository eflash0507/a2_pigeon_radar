import 'dart:convert';
import 'dart:math' as math;

/// Received attributes of one appearance; never a continuously updated state.
class RadarAppearance {
  const RadarAppearance({
    this.hp,
    this.hpMax,
    this.hpPercent,
    this.cp,
    this.gs,
    this.pvpRankCode,
    this.buffCount,
    this.level,
    this.conquerorLevel,
    this.guildName,
    this.position,
    this.inCombat,
    this.movementCode,
  });

  // Decimal text preserves every received integer through JSON and Dart.
  final String? hp;
  final String? hpMax;
  final double? hpPercent;
  final int? cp;
  final int? gs;
  final int? pvpRankCode;
  final int? buffCount;
  final int? level;
  final int? conquerorLevel;
  final String? guildName;
  final ({double x, double y, double z})? position;
  final bool? inCombat;
  final int? movementCode;

  // Only these two received movement states were verified in our captures.
  bool get flyingAtAppearance => movementCode == 7 || movementCode == 8;

  static const _keys = {
    'hp',
    'hpMax',
    'hpPercent',
    'cp',
    'gs',
    'pvpRankCode',
    'buffCount',
    'level',
    'conquerorLevel',
    'guildName',
    'position',
  };
  static const _stateKeys = {'inCombat', 'movementCode'};
  static final _decimal = RegExp(r'^(0|[1-9][0-9]{0,18})$');
  static final _maxHp = BigInt.parse('9223372036854775807');

  factory RadarAppearance.fromJson(Object? value) {
    if (value is! Map ||
        !_keys.every(value.containsKey) ||
        !value.keys.every(
          (key) => _keys.contains(key) || _stateKeys.contains(key),
        )) {
      throw const FormatException('invalid_appearance');
    }
    final combat = value['inCombat'];
    if (combat != null && combat is! bool) {
      throw const FormatException('invalid_appearance_combat');
    }
    final hp = _health(value['hp']);
    final hpMax = _health(value['hpMax']);
    final ratio = value['hpPercent'];
    if ((hp == null) != (hpMax == null)) {
      throw const FormatException('invalid_appearance_health_pair');
    }
    if (ratio != null &&
        (ratio is! num ||
            !ratio.isFinite ||
            ratio < 0 ||
            hp == null ||
            hpMax == null ||
            hpMax == '0')) {
      throw const FormatException('invalid_appearance_ratio');
    }
    if (hp != null && hpMax != null && hpMax != '0') {
      final expected =
          100.0 * BigInt.parse(hp).toDouble() / BigInt.parse(hpMax).toDouble();
      if (ratio is! num ||
          (ratio - expected).abs() >
              math.max(1e-9, 1e-12 * math.max(ratio.abs(), expected.abs()))) {
        throw const FormatException('invalid_appearance_ratio');
      }
    }
    final guild = value['guildName'];
    if (guild != null &&
        (guild is! String || utf8.encode(guild).length > 255)) {
      throw const FormatException('invalid_appearance_guild');
    }
    final point = value['position'];
    ({double x, double y, double z})? position;
    if (point != null) {
      if (point is! Map ||
          point.length != 3 ||
          !point.keys.every(const {'x', 'y', 'z'}.contains) ||
          !point.values.every((v) => v is num && v.isFinite)) {
        throw const FormatException('invalid_appearance_position');
      }
      position = (
        x: (point['x'] as num).toDouble(),
        y: (point['y'] as num).toDouble(),
        z: (point['z'] as num).toDouble(),
      );
    }
    return RadarAppearance(
      hp: hp,
      hpMax: hpMax,
      hpPercent: (ratio as num?)?.toDouble(),
      cp: _integer(value['cp'], 0x7fffffffffffffff),
      gs: _integer(value['gs'], 0x7fffffff),
      pvpRankCode: _integer(value['pvpRankCode'], 0x7fffffff),
      buffCount: _integer(value['buffCount'], 128),
      level: _integer(value['level'], 0x7fffffff),
      conquerorLevel: _integer(value['conquerorLevel'], 0x7fffffff),
      guildName: guild as String?,
      position: position,
      inCombat: combat as bool?,
      movementCode: _integer(value['movementCode'], 255),
    );
  }

  static String? _health(Object? value) {
    if (value == null) return null;
    if (value is! String ||
        _decimal.stringMatch(value) != value ||
        BigInt.parse(value) > _maxHp) {
      throw const FormatException('invalid_appearance_health');
    }
    return value;
  }

  static int? _integer(Object? value, int maximum) {
    if (value == null) return null;
    if (value is! int || value < 0 || value > maximum) {
      throw const FormatException('invalid_appearance_integer');
    }
    return value;
  }
}
