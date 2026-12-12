import 'radar_appearance.dart';
import 'radar_health.dart';
import 'radar_distance.dart';

enum RadarClass {
  gladiator,
  templar,
  ranger,
  assassin,
  elementalist,
  sorcerer,
  cleric,
  chanter,
  fighter,
  unknown,
}

class RadarContact {
  const RadarContact({
    required this.key,
    required this.entityId,
    required this.name,
    required this.factionCode,
    required this.classCode,
    required this.characterClass,
    required this.lastAppearanceSequence,
    this.appearance,
    this.activity,
    this.health,
    this.distance,
  });

  final String key;
  final int entityId;
  final String name;
  final int? factionCode;
  final int? classCode;
  final RadarClass characterClass;
  final RadarAppearance? appearance;
  // Latest received state; null means a legacy producer without this extension.
  final ({bool? inCombat, bool? isFlying})? activity;
  // Absent until a health notification; unknown received values never fall back.
  final RadarHealth? health;
  // Optional shared diagnostic; malformed data cannot reject the player.
  final RadarDistance? distance;

  // Local roster order; this is neither a packet field nor a game timestamp.
  final int lastAppearanceSequence;

  factory RadarContact.fromJson(Map<String, Object?> json) {
    final key = json['key'];
    final entityId = json['entityId'];
    final name = json['name'];
    final faction = json['factionCode'];
    final classCode = json['classCode'];
    final classKey = json['classKey'];
    final sequence = json['lastAppearanceSequence'];
    ({bool? inCombat, bool? isFlying})? activity;
    if (json.containsKey('activity')) {
      final raw = json['activity'];
      if (raw is! Map ||
          raw.length != 2 ||
          !raw.keys.every(const {'inCombat', 'isFlying'}.contains) ||
          !raw.values.every((value) => value == null || value is bool)) {
        throw const FormatException('invalid_contact_activity');
      }
      activity = (
        inCombat: raw['inCombat'] as bool?,
        isFlying: raw['isFlying'] as bool?,
      );
    }
    if (key is! String ||
        key.isEmpty ||
        key.length > 512 ||
        entityId is! int ||
        entityId <= 0 ||
        entityId > 0xffffffff ||
        name is! String ||
        name.isEmpty ||
        name.length > 256 ||
        (faction != null && faction is! int) ||
        (classCode != null && classCode is! int) ||
        classKey is! String ||
        sequence is! int ||
        sequence <= 0) {
      throw const FormatException('invalid_contact');
    }
    return RadarContact(
      key: key,
      entityId: entityId,
      name: name,
      lastAppearanceSequence: sequence,
      factionCode: faction as int?,
      classCode: classCode as int?,
      characterClass: RadarClass.values.firstWhere(
        (value) => value.name == classKey,
        orElse: () => RadarClass.unknown,
      ),
      appearance:
          json['appearance'] == null
              ? null
              : RadarAppearance.fromJson(json['appearance']),
      activity: activity,
      distance:
          json.containsKey('distance')
              ? RadarDistance.fromJson(json['distance'])
              : null,
      health:
          json.containsKey('health')
              ? RadarHealth.fromJson(json['health'])
              : null,
    );
  }
}
