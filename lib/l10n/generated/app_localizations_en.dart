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
  String get windowOpacity => 'Window opacity';

  @override
  String windowOpacityValue(int percent) {
    return 'Opacity: $percent%';
  }

  @override
  String get windowOpacityError => 'Could not change window opacity. Try the slider again.';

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
  String get observationNotice => 'Up to ten displayed players per faction, newest detections first. An empty list does not mean the area is empty.';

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
  String groupCountDescription(int displayed, int total, int limit) {
    return '$displayed displayed · $total tracked. Up to $limit rows per faction.';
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

  @override
  String get appearanceAt => 'at appearance';

  @override
  String get appearanceFlying => 'Flying at appearance';

  @override
  String get appearanceFlightUnknown => 'Flight not confirmed at appearance';

  @override
  String get appearanceInCombat => 'Combat flag at appearance';

  @override
  String get appearanceOutOfCombat => 'Out-of-combat flag at appearance';

  @override
  String get appearanceCombatUnknown => 'Unknown combat state at appearance';

  @override
  String get activityFlying => 'Flying — last received state';

  @override
  String get activityNotFlying => 'Flight not indicated — last received state';

  @override
  String get activityFlightUnknown => 'Unknown flight state — last received state';

  @override
  String get activityInCombat => 'Combat flag — last received state';

  @override
  String get activityOutOfCombat => 'Out-of-combat flag — last received state';

  @override
  String get activityCombatUnknown => 'Unknown combat state — last received state';

  @override
  String get healthNotice => 'HP — last received state';

  @override
  String get healthPercentageNotice => 'Percentage calculated from the last received HP and maximum HP.';

  @override
  String get healthMaximumUnavailable => 'Received maximum HP is unknown or zero: percentage unavailable.';

  @override
  String get healthCurrentUnknown => 'Received HP is unknown: percentage unavailable.';

  @override
  String get healthInconsistent => 'Received HP exceeds the last received maximum: percentage unavailable.';

  @override
  String get appearanceNotice => 'Values received at appearance, not continuously updated.';

  @override
  String appearanceBuffs(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count buffs',
      one: '1 buff',
      zero: '0 buffs',
    );
    return '$_temp0';
  }

  @override
  String get appearanceBuffsUnknown => '— buffs';

  @override
  String get appearanceBuffsNotice => 'Buffs only at appearance, excluding debuffs and passives. — if the list or an effect type is unknown.';

  @override
  String get appearanceUnknown => '—';

  @override
  String appearanceCp(String value) {
    return 'CP $value';
  }

  @override
  String appearanceGs(String value) {
    return 'GS $value';
  }

  @override
  String appearanceHp(String value) {
    return 'HP $value';
  }

  @override
  String appearanceHpPair(String current, String maximum) {
    return 'Received HP: $current / $maximum';
  }

  @override
  String get appearanceHpAboveMax => 'Received HP exceeds the received maximum; raw ratio is not capped.';

  @override
  String appearanceRank(String name) {
    return 'Rank: $name';
  }

  @override
  String appearanceLevel(String value) {
    return 'Level: $value';
  }

  @override
  String appearanceConquerorLevel(String value) {
    return 'Conqueror level: $value';
  }

  @override
  String appearanceGuild(String name) {
    return 'Guild: $name';
  }

  @override
  String appearancePosition(String x, String y, String z) {
    return 'Received position: X $x · Y $y · Z $z';
  }

  @override
  String appearanceRankName(String grade) {
    String _temp0 = intl.Intl.selectLogic(
      grade,
      {
        'g1': 'Supreme Commander',
        'g2': 'Commander',
        'g3': 'Marshal',
        'g4': 'General',
        'g5': '5-Star Officer',
        'g6': '4-Star Officer',
        'g7': '3-Star Officer',
        'g8': '2-Star Officer',
        'g9': '1-Star Officer',
        'g10': 'First-Class Soldier',
        'g11': 'Second-Class Soldier',
        'g12': 'Third-Class Soldier',
        'g13': 'Fourth-Class Soldier',
        'g14': 'Fifth-Class Soldier',
        'g15': 'Sixth-Class Soldier',
        'g16': 'Seventh-Class Soldier',
        'g17': 'Eighth-Class Soldier',
        'g18': 'Ninth-Class Soldier',
        'g19': 'Trainee',
        'other': 'Unknown rank',
      },
    );
    return '$_temp0';
  }

  @override
  String get viewMode => 'Display mode';

  @override
  String get viewFarm => 'Farm';

  @override
  String get viewRaid => 'Raid';

  @override
  String get viewWatch => 'Watch';

  @override
  String get viewExpand => 'Show player cards';

  @override
  String get viewModeError => 'Could not resize the window. Try again.';

  @override
  String displayedPlayersCompact(int count) {
    return '$count displayed';
  }

  @override
  String trackedPlayers(int count) {
    return '$count tracked';
  }

  @override
  String get compactObservationNotice => 'Nearby contacts received, not a zone census. Newest detections first; an empty list does not mean the area is empty.';

  @override
  String get viewInformation => 'About tracked contacts';

  @override
  String get networkAuto => 'Auto';

  @override
  String get networkAutoDetecting => 'Finding network interface…';

  @override
  String get networkAutoNoMatch => 'No matching interface. Choose one in the network menu.';

  @override
  String get networkAutoAmbiguous => 'Multiple interfaces match. Choose one in the network menu.';

  @override
  String get statusReconnecting => 'Reconnecting…';

  @override
  String get errorAionFormat => 'Capture stopped: this game format requires an update.';

  @override
  String get positionTest => 'Position test';

  @override
  String get positionTestError => 'Could not open the position test.';

  @override
  String distanceEstimate(String value) {
    return '≈${value}m';
  }

  @override
  String get distanceUnknown => '—m';

  @override
  String get distanceRecent => 'Recent points.';

  @override
  String get distanceOld => '* Old points.';

  @override
  String get distanceUnavailable => 'Distance unavailable.';

  @override
  String get distanceFeedExpired => 'Position feed has not updated for over 3 s.';

  @override
  String distanceAges(String own, String contact) {
    return 'Own age: $own s · contact: $contact s';
  }

  @override
  String distanceSources(String own, String contact) {
    return 'Own source: $own · contact: $contact';
  }

  @override
  String get distanceNotice => 'Distance between the last received points. ≈: 100 units/m conversion not locally calibrated.';

  @override
  String get pvpHistory => 'PvP history';

  @override
  String get pvpEmpty => 'No PvP encounters observed.';

  @override
  String get pvpIncoming => 'Incoming';

  @override
  String get pvpOutgoing => 'Outgoing';

  @override
  String pvpVersus(String name) {
    return 'VS Me · $name';
  }

  @override
  String get pvpOngoing => 'Ongoing';

  @override
  String get pvpOwnZero => '☠ Me · 0 HP';

  @override
  String get pvpOpponentZero => '☠ Opponent · 0 HP';

  @override
  String get pvpUnfinished => 'Unfinished';
}
