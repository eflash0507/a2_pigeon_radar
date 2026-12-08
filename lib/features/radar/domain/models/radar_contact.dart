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
  });

  final String key;
  final int entityId;
  final String name;
  final int? factionCode;
  final int? classCode;
  final RadarClass characterClass;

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
    );
  }
}
