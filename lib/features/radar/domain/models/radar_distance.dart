/// Optional diagnostic: geometry between two received points, not a current fix.
class RadarDistance {
  const RadarDistance({
    required this.approximateMeters,
    required this.ownAgeSeconds,
    required this.contactAgeSeconds,
    required this.state,
    required this.observedAt,
    this.ownSource,
    this.contactSource,
  });

  const RadarDistance.unavailable()
    : approximateMeters = null,
      ownAgeSeconds = null,
      contactAgeSeconds = null,
      state = 'invalid',
      observedAt = 0,
      ownSource = null,
      contactSource = null;

  final double? approximateMeters;
  final double? ownAgeSeconds;
  final double? contactAgeSeconds;
  final String state;
  final double observedAt;
  final String? ownSource;
  final String? contactSource;

  static const _keys = {
    'approximateMeters',
    'ownAgeSeconds',
    'contactAgeSeconds',
    'state',
    'observedAt',
    'ownSource',
    'contactSource',
  };

  // A diagnostic failure must never reject a valid player or stop capture.
  factory RadarDistance.fromJson(Object? raw) {
    if (raw is! Map ||
        raw.length != _keys.length ||
        !raw.keys.every(_keys.contains)) {
      return const RadarDistance.unavailable();
    }
    bool number(Object? value) => value is num && value.isFinite && value >= 0;
    bool nullableNumber(Object? value) => value == null || number(value);
    bool source(Object? value) =>
        value == null ||
        (value is String && value.isNotEmpty && value.length <= 32);
    final state = raw['state'];
    if (!const {'recent', 'old', 'missing', 'invalid'}.contains(state) ||
        !number(raw['observedAt']) ||
        !nullableNumber(raw['approximateMeters']) ||
        !nullableNumber(raw['ownAgeSeconds']) ||
        !nullableNumber(raw['contactAgeSeconds']) ||
        !source(raw['ownSource']) ||
        !source(raw['contactSource'])) {
      return const RadarDistance.unavailable();
    }
    if ((state == 'recent' || state == 'old') &&
        (raw['approximateMeters'] == null ||
            raw['ownAgeSeconds'] == null ||
            raw['contactAgeSeconds'] == null)) {
      return const RadarDistance.unavailable();
    }
    if ((state == 'missing' || state == 'invalid') &&
        raw['approximateMeters'] != null) {
      return const RadarDistance.unavailable();
    }
    return RadarDistance(
      approximateMeters: (raw['approximateMeters'] as num?)?.toDouble(),
      ownAgeSeconds: (raw['ownAgeSeconds'] as num?)?.toDouble(),
      contactAgeSeconds: (raw['contactAgeSeconds'] as num?)?.toDouble(),
      state: state as String,
      observedAt: (raw['observedAt'] as num).toDouble(),
      ownSource: raw['ownSource'] as String?,
      contactSource: raw['contactSource'] as String?,
    );
  }

  ({double? meters, double? ownAge, double? contactAge, bool old, bool expired})
  viewAt(double now) {
    final elapsed = now - observedAt;
    final validTime = now.isFinite && elapsed.isFinite && elapsed >= 0;
    final expired = validTime && observedAt > 0 && elapsed > 3;
    final ownAge =
        validTime && ownAgeSeconds != null ? ownAgeSeconds! + elapsed : null;
    final contactAge =
        validTime && contactAgeSeconds != null
            ? contactAgeSeconds! + elapsed
            : null;
    final available =
        validTime &&
        !expired &&
        (state == 'recent' || state == 'old') &&
        approximateMeters != null &&
        approximateMeters!.isFinite &&
        approximateMeters! >= 0 &&
        ownAge != null &&
        ownAge.isFinite &&
        ownAge >= 0 &&
        contactAge != null &&
        contactAge.isFinite &&
        contactAge >= 0;
    return (
      meters: available ? approximateMeters : null,
      ownAge: ownAge,
      contactAge: contactAge,
      old: available && (state == 'old' || ownAge >= 2 || contactAge >= 2),
      expired: expired,
    );
  }
}
