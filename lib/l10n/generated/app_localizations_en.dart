// ignore: unused_import
import 'package:intl/intl.dart' as intl;
import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AppLocalizationsEn extends AppLocalizations {
  AppLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get appTitle => 'A2 pigeon radar';

  @override
  String get networkAdapter => 'Network interface';

  @override
  String get noAdapters => 'No interface available';

  @override
  String get start => 'Start';

  @override
  String get stop => 'Stop';

  @override
  String get retry => 'Retry';

  @override
  String get emptyPlayers => 'No player displayed';

  @override
  String get observationNotice => 'Up to ten tracked players per faction, newest detections first. An empty list does not mean the area is empty.';

  @override
  String get statusIdle => 'Ready';

  @override
  String get statusInitializing => 'Initializing…';

  @override
  String get statusWaiting => 'Waiting for game traffic…';

  @override
  String get statusSyncing => 'Synchronizing…';

  @override
  String get statusCapturing => 'Capture active';

  @override
  String get statusStopped => 'Stopped';

  @override
  String get errorNpcap => 'Npcap is unavailable. Check its installation, then retry.';

  @override
  String get errorPermission => 'Capture permission was denied. Check Npcap permissions, then retry.';

  @override
  String get errorDevice => 'This interface is unavailable. Select another one or retry.';

  @override
  String get errorPython => 'The application’s Python runtime is unavailable or incompatible. Reinstall A2 pigeon radar.';

  @override
  String get errorBackend => 'The local capture service is missing from this application folder.';

  @override
  String get errorDecoder => 'The decoder files do not match this version.';

  @override
  String get errorProtocol => 'The capture service returned an unsupported message. The list was cleared.';

  @override
  String get errorStream => 'Capture synchronization was lost. The list was cleared; retry.';

  @override
  String get errorCapacity => 'The capture limit was reached. The list was cleared; retry.';

  @override
  String get errorTimeout => 'The capture service did not respond. Retry.';

  @override
  String get errorCapture => 'Capture was interrupted. The list was cleared; retry.';

  @override
  String get factionElyos => 'Ely';

  @override
  String get factionAsmodian => 'Asmo';

  @override
  String get factionUnknown => 'Unknown faction';

  @override
  String get classGladiator => 'Gladiator';

  @override
  String get classTemplar => 'Templar';

  @override
  String get classRanger => 'Ranger';

  @override
  String get classAssassin => 'Assassin';

  @override
  String get classElementalist => 'Spiritmaster';

  @override
  String get classSorcerer => 'Sorcerer';

  @override
  String get classCleric => 'Cleric';

  @override
  String get classChanter => 'Chanter';

  @override
  String get classFighter => 'Fighter';

  @override
  String get classUnknown => 'Unknown class';

  @override
  String displayedPlayers(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count players displayed',
      one: '1 player displayed',
      zero: '0 players displayed',
    );
    return '$_temp0';
  }

  @override
  String opposingFaction(String faction) {
    return 'Opposing faction — $faction';
  }

  @override
  String ownFaction(String faction) {
    return 'My faction — $faction';
  }

  @override
  String get factionElyosPlural => 'Elyos';

  @override
  String get factionAsmodiansPlural => 'Asmodians';

  @override
  String groupCount(int count, int limit) {
    return '$count/$limit';
  }

  @override
  String muteFactionSound(String faction) {
    return 'Mute $faction sound';
  }

  @override
  String enableFactionSound(String faction) {
    return 'Enable $faction sound';
  }

  @override
  String factionSound(String faction) {
    return '$faction sound';
  }

  @override
  String get soundEnabled => 'Enabled';

  @override
  String get soundDisabled => 'Disabled';
}
