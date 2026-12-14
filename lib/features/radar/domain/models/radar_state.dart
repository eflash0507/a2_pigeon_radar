import 'dart:collection';

import 'radar_contact.dart';

enum RadarStatus {
  idle,
  waiting,
  syncing,
  reconnecting,
  capturing,
  stopped,
  error,
}

enum PvpOutcome { ongoing, ownZero, opponentZero, unfinished }

/// First direct exchange, frozen except for a single outcome transition.
class PvpEncounter {
  const PvpEncounter({
    required this.id,
    required this.startedAt,
    required this.incoming,
    required this.ownName,
    required this.ownClass,
    required this.ownLevel,
    required this.opponent,
    required this.outcome,
  });

  final String id;
  final double startedAt;
  final bool incoming;
  final String ownName;
  final RadarClass ownClass;
  final int? ownLevel;
  final RadarContact opponent;
  final PvpOutcome outcome;

  factory PvpEncounter.fromJson(Object? raw) {
    if (raw is! Map) throw const FormatException('pvp_entry');
    final id = raw['id'];
    final startedAt = raw['startedAt'];
    final incoming = raw['incoming'];
    final ownName = raw['ownName'];
    final ownClass = RadarClass.values.asNameMap()[raw['ownClass']];
    final ownLevel = raw['ownLevel'];
    final opponent = raw['opponent'];
    final outcome = PvpOutcome.values.asNameMap()[raw['outcome']];
    if (id is! String ||
        id.isEmpty ||
        id.length > 512 ||
        startedAt is! num ||
        !startedAt.isFinite ||
        startedAt < 0 ||
        startedAt > 8640000000000 ||
        incoming is! bool ||
        ownName is! String ||
        ownName.isEmpty ||
        ownName.length > 256 ||
        ownClass == null ||
        (ownLevel != null &&
            (ownLevel is! int || ownLevel < 0 || ownLevel > 0x7fffffff)) ||
        opponent is! Map<String, Object?> ||
        opponent['factionCode'] != 1 ||
        outcome == null) {
      throw const FormatException('pvp_entry');
    }
    return PvpEncounter(
      id: id,
      startedAt: startedAt.toDouble(),
      incoming: incoming,
      ownName: ownName,
      ownClass: ownClass,
      ownLevel: ownLevel as int?,
      opponent: RadarContact.fromJson(opponent),
      outcome: outcome,
    );
  }

  PvpEncounter finish(PvpOutcome result) {
    if (outcome != PvpOutcome.ongoing || result == outcome) return this;
    return PvpEncounter(
      id: id,
      startedAt: startedAt,
      incoming: incoming,
      ownName: ownName,
      ownClass: ownClass,
      ownLevel: ownLevel,
      opponent: opponent,
      outcome: result,
    );
  }
}

class NetworkAdapter {
  const NetworkAdapter({required this.id, required this.name});
  final String id;
  final String name;
}

class RadarState {
  RadarState({
    this.status = RadarStatus.idle,
    this.revision = -1,
    List<RadarContact> players = const [],
    List<PvpEncounter> pvpHistory = const [],
    List<NetworkAdapter> adapters = const [],
    this.selectedAdapterId,
    this.errorCode,
    this.busy = false,
    this.captureRequested = false,
    this.elySoundEnabled = true,
    this.asmoSoundEnabled = true,
    this.soundSettingsPending = false,
  }) : players = List.unmodifiable(players),
       // Preserve identity across unrelated roster snapshots.
       pvpHistory =
           pvpHistory is UnmodifiableListView<PvpEncounter>
               ? pvpHistory
               : UnmodifiableListView(List.of(pvpHistory)),
       adapters = List.unmodifiable(adapters);

  final RadarStatus status;
  final int revision;
  final List<RadarContact> players;
  final List<PvpEncounter> pvpHistory;
  final List<NetworkAdapter> adapters;
  final String? selectedAdapterId;
  final String? errorCode;
  final bool busy;
  final bool captureRequested;
  final bool elySoundEnabled;
  final bool asmoSoundEnabled;
  final bool soundSettingsPending;

  bool get canChangeSound =>
      !busy &&
      !soundSettingsPending &&
      status != RadarStatus.error &&
      status != RadarStatus.reconnecting;

  int get count => players.length;
  bool get canStart =>
      !busy &&
      !soundSettingsPending &&
      !captureRequested &&
      adapters.isNotEmpty &&
      status != RadarStatus.error;

  RadarState copyWith({
    RadarStatus? status,
    int? revision,
    List<RadarContact>? players,
    List<PvpEncounter>? pvpHistory,
    List<NetworkAdapter>? adapters,
    String? selectedAdapterId,
    bool clearSelection = false,
    String? errorCode,
    bool clearError = false,
    bool? busy,
    bool? captureRequested,
    bool? elySoundEnabled,
    bool? asmoSoundEnabled,
    bool? soundSettingsPending,
  }) => RadarState(
    status: status ?? this.status,
    revision: revision ?? this.revision,
    players: players ?? this.players,
    pvpHistory: pvpHistory ?? this.pvpHistory,
    adapters: adapters ?? this.adapters,
    selectedAdapterId:
        clearSelection ? null : selectedAdapterId ?? this.selectedAdapterId,
    errorCode: clearError ? null : errorCode ?? this.errorCode,
    busy: busy ?? this.busy,
    captureRequested: captureRequested ?? this.captureRequested,
    elySoundEnabled: elySoundEnabled ?? this.elySoundEnabled,
    asmoSoundEnabled: asmoSoundEnabled ?? this.asmoSoundEnabled,
    soundSettingsPending: soundSettingsPending ?? this.soundSettingsPending,
  );
}

/// A visual projection of the full roster. Hidden contacts remain in RadarState.
class RadarGroupedList {
  RadarGroupedList._({
    required this.ownFactionCode,
    required this.visibleLimit,
    required this.opposingTotal,
    required this.ownTotal,
    required List<RadarContact> opposingPlayers,
    required List<RadarContact> ownPlayers,
  }) : opposingPlayers = List.unmodifiable(opposingPlayers),
       ownPlayers = List.unmodifiable(ownPlayers);

  static const perFactionLimit = 10;
  final int visibleLimit;
  final int ownFactionCode;
  final int opposingTotal;
  final int ownTotal;
  final List<RadarContact> opposingPlayers;
  final List<RadarContact> ownPlayers;

  int get opposingFactionCode => ownFactionCode == 1 ? 2 : 1;
  int get displayedCount => opposingPlayers.length + ownPlayers.length;

  factory RadarGroupedList.fromContacts(
    List<RadarContact> contacts, {
    required int ownFactionCode,
    int visibleLimit = perFactionLimit,
  }) {
    if (ownFactionCode != 1 && ownFactionCode != 2) {
      throw ArgumentError.value(ownFactionCode, 'ownFactionCode');
    }
    if (visibleLimit != perFactionLimit && visibleLimit != 16) {
      throw ArgumentError.value(visibleLimit, 'visibleLimit');
    }
    final opposing = <RadarContact>[];
    final own = <RadarContact>[];
    final opposingFaction = ownFactionCode == 1 ? 2 : 1;
    for (final contact in contacts) {
      if (contact.factionCode == ownFactionCode) {
        own.add(contact);
      } else if (contact.factionCode == opposingFaction) {
        opposing.add(contact);
      }
    }
    int mostRecentFirst(RadarContact a, RadarContact b) {
      final order = b.lastAppearanceSequence.compareTo(
        a.lastAppearanceSequence,
      );
      return order != 0 ? order : a.key.compareTo(b.key);
    }

    opposing.sort(mostRecentFirst);
    own.sort(mostRecentFirst);
    return RadarGroupedList._(
      ownFactionCode: ownFactionCode,
      visibleLimit: visibleLimit,
      opposingTotal: opposing.length,
      ownTotal: own.length,
      opposingPlayers: opposing.take(visibleLimit).toList(),
      ownPlayers: own.take(visibleLimit).toList(),
    );
  }
}
