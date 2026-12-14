import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter/widgets.dart';
import 'package:flutter_localizations/flutter_localizations.dart';
import 'package:intl/intl.dart' as intl;

import 'app_localizations_en.dart';
import 'app_localizations_fr.dart';

// ignore_for_file: type=lint

/// Callers can lookup localized strings with an instance of AppLocalizations
/// returned by `AppLocalizations.of(context)`.
///
/// Applications need to include `AppLocalizations.delegate()` in their app's
/// `localizationDelegates` list, and the locales they support in the app's
/// `supportedLocales` list. For example:
///
/// ```dart
/// import 'generated/app_localizations.dart';
///
/// return MaterialApp(
///   localizationsDelegates: AppLocalizations.localizationsDelegates,
///   supportedLocales: AppLocalizations.supportedLocales,
///   home: MyApplicationHome(),
/// );
/// ```
///
/// ## Update pubspec.yaml
///
/// Please make sure to update your pubspec.yaml to include the following
/// packages:
///
/// ```yaml
/// dependencies:
///   # Internationalization support.
///   flutter_localizations:
///     sdk: flutter
///   intl: any # Use the pinned version from flutter_localizations
///
///   # Rest of dependencies
/// ```
///
/// ## iOS Applications
///
/// iOS applications define key application metadata, including supported
/// locales, in an Info.plist file that is built into the application bundle.
/// To configure the locales supported by your app, you’ll need to edit this
/// file.
///
/// First, open your project’s ios/Runner.xcworkspace Xcode workspace file.
/// Then, in the Project Navigator, open the Info.plist file under the Runner
/// project’s Runner folder.
///
/// Next, select the Information Property List item, select Add Item from the
/// Editor menu, then select Localizations from the pop-up menu.
///
/// Select and expand the newly-created Localizations item then, for each
/// locale your application supports, add a new item and select the locale
/// you wish to add from the pop-up menu in the Value field. This list should
/// be consistent with the languages listed in the AppLocalizations.supportedLocales
/// property.
abstract class AppLocalizations {
  AppLocalizations(String locale) : localeName = intl.Intl.canonicalizedLocale(locale.toString());

  final String localeName;

  static AppLocalizations of(BuildContext context) {
    return Localizations.of<AppLocalizations>(context, AppLocalizations)!;
  }

  static const LocalizationsDelegate<AppLocalizations> delegate = _AppLocalizationsDelegate();

  /// A list of this localizations delegate along with the default localizations
  /// delegates.
  ///
  /// Returns a list of localizations delegates containing this delegate along with
  /// GlobalMaterialLocalizations.delegate, GlobalCupertinoLocalizations.delegate,
  /// and GlobalWidgetsLocalizations.delegate.
  ///
  /// Additional delegates can be added by appending to this list in
  /// MaterialApp. This list does not have to be used at all if a custom list
  /// of delegates is preferred or required.
  static const List<LocalizationsDelegate<dynamic>> localizationsDelegates = <LocalizationsDelegate<dynamic>>[
    delegate,
    GlobalMaterialLocalizations.delegate,
    GlobalCupertinoLocalizations.delegate,
    GlobalWidgetsLocalizations.delegate,
  ];

  /// A list of this localizations delegate's supported locales.
  static const List<Locale> supportedLocales = <Locale>[
    Locale('en'),
    Locale('fr')
  ];

  /// No description provided for @appTitle.
  ///
  /// In en, this message translates to:
  /// **'A2 pigeon radar'**
  String get appTitle;

  /// No description provided for @windowOpacity.
  ///
  /// In en, this message translates to:
  /// **'Window opacity'**
  String get windowOpacity;

  /// No description provided for @windowOpacityValue.
  ///
  /// In en, this message translates to:
  /// **'Opacity: {percent}%'**
  String windowOpacityValue(int percent);

  /// No description provided for @windowOpacityError.
  ///
  /// In en, this message translates to:
  /// **'Could not change window opacity. Try the slider again.'**
  String get windowOpacityError;

  /// No description provided for @networkAdapter.
  ///
  /// In en, this message translates to:
  /// **'Network interface'**
  String get networkAdapter;

  /// No description provided for @noAdapters.
  ///
  /// In en, this message translates to:
  /// **'No interface available'**
  String get noAdapters;

  /// No description provided for @start.
  ///
  /// In en, this message translates to:
  /// **'Start'**
  String get start;

  /// No description provided for @stop.
  ///
  /// In en, this message translates to:
  /// **'Stop'**
  String get stop;

  /// No description provided for @retry.
  ///
  /// In en, this message translates to:
  /// **'Retry'**
  String get retry;

  /// No description provided for @emptyPlayers.
  ///
  /// In en, this message translates to:
  /// **'No player displayed'**
  String get emptyPlayers;

  /// No description provided for @observationNotice.
  ///
  /// In en, this message translates to:
  /// **'Up to ten displayed players per faction, newest detections first. An empty list does not mean the area is empty.'**
  String get observationNotice;

  /// No description provided for @statusIdle.
  ///
  /// In en, this message translates to:
  /// **'Ready'**
  String get statusIdle;

  /// No description provided for @statusInitializing.
  ///
  /// In en, this message translates to:
  /// **'Initializing…'**
  String get statusInitializing;

  /// No description provided for @statusWaiting.
  ///
  /// In en, this message translates to:
  /// **'Waiting for game traffic…'**
  String get statusWaiting;

  /// No description provided for @statusSyncing.
  ///
  /// In en, this message translates to:
  /// **'Synchronizing…'**
  String get statusSyncing;

  /// No description provided for @statusCapturing.
  ///
  /// In en, this message translates to:
  /// **'Capture active'**
  String get statusCapturing;

  /// No description provided for @statusStopped.
  ///
  /// In en, this message translates to:
  /// **'Stopped'**
  String get statusStopped;

  /// No description provided for @errorNpcap.
  ///
  /// In en, this message translates to:
  /// **'Npcap is unavailable. Check its installation, then retry.'**
  String get errorNpcap;

  /// No description provided for @errorPermission.
  ///
  /// In en, this message translates to:
  /// **'Capture permission was denied. Check Npcap permissions, then retry.'**
  String get errorPermission;

  /// No description provided for @errorDevice.
  ///
  /// In en, this message translates to:
  /// **'This interface is unavailable. Select another one or retry.'**
  String get errorDevice;

  /// No description provided for @errorPython.
  ///
  /// In en, this message translates to:
  /// **'The application’s Python runtime is unavailable or incompatible. Reinstall A2 pigeon radar.'**
  String get errorPython;

  /// No description provided for @errorBackend.
  ///
  /// In en, this message translates to:
  /// **'The local capture service is missing from this application folder.'**
  String get errorBackend;

  /// No description provided for @errorDecoder.
  ///
  /// In en, this message translates to:
  /// **'The decoder files do not match this version.'**
  String get errorDecoder;

  /// No description provided for @errorProtocol.
  ///
  /// In en, this message translates to:
  /// **'The capture service returned an unsupported message. The list was cleared.'**
  String get errorProtocol;

  /// No description provided for @errorStream.
  ///
  /// In en, this message translates to:
  /// **'Capture synchronization was lost. The list was cleared; retry.'**
  String get errorStream;

  /// No description provided for @errorCapacity.
  ///
  /// In en, this message translates to:
  /// **'The capture limit was reached. The list was cleared; retry.'**
  String get errorCapacity;

  /// No description provided for @errorTimeout.
  ///
  /// In en, this message translates to:
  /// **'The capture service did not respond. Retry.'**
  String get errorTimeout;

  /// No description provided for @errorCapture.
  ///
  /// In en, this message translates to:
  /// **'Capture was interrupted. The list was cleared; retry.'**
  String get errorCapture;

  /// No description provided for @factionElyos.
  ///
  /// In en, this message translates to:
  /// **'Ely'**
  String get factionElyos;

  /// No description provided for @factionAsmodian.
  ///
  /// In en, this message translates to:
  /// **'Asmo'**
  String get factionAsmodian;

  /// No description provided for @factionUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown faction'**
  String get factionUnknown;

  /// No description provided for @classGladiator.
  ///
  /// In en, this message translates to:
  /// **'Gladiator'**
  String get classGladiator;

  /// No description provided for @classTemplar.
  ///
  /// In en, this message translates to:
  /// **'Templar'**
  String get classTemplar;

  /// No description provided for @classRanger.
  ///
  /// In en, this message translates to:
  /// **'Ranger'**
  String get classRanger;

  /// No description provided for @classAssassin.
  ///
  /// In en, this message translates to:
  /// **'Assassin'**
  String get classAssassin;

  /// No description provided for @classElementalist.
  ///
  /// In en, this message translates to:
  /// **'Spiritmaster'**
  String get classElementalist;

  /// No description provided for @classSorcerer.
  ///
  /// In en, this message translates to:
  /// **'Sorcerer'**
  String get classSorcerer;

  /// No description provided for @classCleric.
  ///
  /// In en, this message translates to:
  /// **'Cleric'**
  String get classCleric;

  /// No description provided for @classChanter.
  ///
  /// In en, this message translates to:
  /// **'Chanter'**
  String get classChanter;

  /// No description provided for @classFighter.
  ///
  /// In en, this message translates to:
  /// **'Fighter'**
  String get classFighter;

  /// No description provided for @classUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown class'**
  String get classUnknown;

  /// No description provided for @displayedPlayers.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{0 players displayed} =1{1 player displayed} other{{count} players displayed}}'**
  String displayedPlayers(int count);

  /// No description provided for @opposingFaction.
  ///
  /// In en, this message translates to:
  /// **'Opposing faction — {faction}'**
  String opposingFaction(String faction);

  /// No description provided for @ownFaction.
  ///
  /// In en, this message translates to:
  /// **'My faction — {faction}'**
  String ownFaction(String faction);

  /// No description provided for @factionElyosPlural.
  ///
  /// In en, this message translates to:
  /// **'Elyos'**
  String get factionElyosPlural;

  /// No description provided for @factionAsmodiansPlural.
  ///
  /// In en, this message translates to:
  /// **'Asmodians'**
  String get factionAsmodiansPlural;

  /// No description provided for @groupCount.
  ///
  /// In en, this message translates to:
  /// **'{count}/{limit}'**
  String groupCount(int count, int limit);

  /// No description provided for @groupCountDescription.
  ///
  /// In en, this message translates to:
  /// **'{displayed} displayed · {total} tracked. Up to {limit} rows per faction.'**
  String groupCountDescription(int displayed, int total, int limit);

  /// No description provided for @muteFactionSound.
  ///
  /// In en, this message translates to:
  /// **'Mute {faction} sound'**
  String muteFactionSound(String faction);

  /// No description provided for @enableFactionSound.
  ///
  /// In en, this message translates to:
  /// **'Enable {faction} sound'**
  String enableFactionSound(String faction);

  /// No description provided for @factionSound.
  ///
  /// In en, this message translates to:
  /// **'{faction} sound'**
  String factionSound(String faction);

  /// No description provided for @soundEnabled.
  ///
  /// In en, this message translates to:
  /// **'Enabled'**
  String get soundEnabled;

  /// No description provided for @soundDisabled.
  ///
  /// In en, this message translates to:
  /// **'Disabled'**
  String get soundDisabled;

  /// No description provided for @appearanceAt.
  ///
  /// In en, this message translates to:
  /// **'at appearance'**
  String get appearanceAt;

  /// No description provided for @appearanceFlying.
  ///
  /// In en, this message translates to:
  /// **'Flying at appearance'**
  String get appearanceFlying;

  /// No description provided for @appearanceFlightUnknown.
  ///
  /// In en, this message translates to:
  /// **'Flight not confirmed at appearance'**
  String get appearanceFlightUnknown;

  /// No description provided for @appearanceInCombat.
  ///
  /// In en, this message translates to:
  /// **'Combat flag at appearance'**
  String get appearanceInCombat;

  /// No description provided for @appearanceOutOfCombat.
  ///
  /// In en, this message translates to:
  /// **'Out-of-combat flag at appearance'**
  String get appearanceOutOfCombat;

  /// No description provided for @appearanceCombatUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown combat state at appearance'**
  String get appearanceCombatUnknown;

  /// No description provided for @activityFlying.
  ///
  /// In en, this message translates to:
  /// **'Flying — last received state'**
  String get activityFlying;

  /// No description provided for @activityNotFlying.
  ///
  /// In en, this message translates to:
  /// **'Flight not indicated — last received state'**
  String get activityNotFlying;

  /// No description provided for @activityFlightUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown flight state — last received state'**
  String get activityFlightUnknown;

  /// No description provided for @activityInCombat.
  ///
  /// In en, this message translates to:
  /// **'Combat flag — last received state'**
  String get activityInCombat;

  /// No description provided for @activityOutOfCombat.
  ///
  /// In en, this message translates to:
  /// **'Out-of-combat flag — last received state'**
  String get activityOutOfCombat;

  /// No description provided for @activityCombatUnknown.
  ///
  /// In en, this message translates to:
  /// **'Unknown combat state — last received state'**
  String get activityCombatUnknown;

  /// No description provided for @healthNotice.
  ///
  /// In en, this message translates to:
  /// **'HP — last received state'**
  String get healthNotice;

  /// No description provided for @healthPercentageNotice.
  ///
  /// In en, this message translates to:
  /// **'Percentage calculated from the last received HP and maximum HP.'**
  String get healthPercentageNotice;

  /// No description provided for @healthMaximumUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Received maximum HP is unknown or zero: percentage unavailable.'**
  String get healthMaximumUnavailable;

  /// No description provided for @healthCurrentUnknown.
  ///
  /// In en, this message translates to:
  /// **'Received HP is unknown: percentage unavailable.'**
  String get healthCurrentUnknown;

  /// No description provided for @healthInconsistent.
  ///
  /// In en, this message translates to:
  /// **'Received HP exceeds the last received maximum: percentage unavailable.'**
  String get healthInconsistent;

  /// No description provided for @appearanceNotice.
  ///
  /// In en, this message translates to:
  /// **'Values received at appearance, not continuously updated.'**
  String get appearanceNotice;

  /// No description provided for @appearanceBuffs.
  ///
  /// In en, this message translates to:
  /// **'{count, plural, =0{0 buffs} =1{1 buff} other{{count} buffs}}'**
  String appearanceBuffs(int count);

  /// No description provided for @appearanceBuffsUnknown.
  ///
  /// In en, this message translates to:
  /// **'— buffs'**
  String get appearanceBuffsUnknown;

  /// No description provided for @appearanceBuffsNotice.
  ///
  /// In en, this message translates to:
  /// **'Buffs only at appearance, excluding debuffs and passives. — if the list or an effect type is unknown.'**
  String get appearanceBuffsNotice;

  /// No description provided for @appearanceUnknown.
  ///
  /// In en, this message translates to:
  /// **'—'**
  String get appearanceUnknown;

  /// No description provided for @appearanceCp.
  ///
  /// In en, this message translates to:
  /// **'CP {value}'**
  String appearanceCp(String value);

  /// No description provided for @appearanceGs.
  ///
  /// In en, this message translates to:
  /// **'GS {value}'**
  String appearanceGs(String value);

  /// No description provided for @appearanceHp.
  ///
  /// In en, this message translates to:
  /// **'HP {value}'**
  String appearanceHp(String value);

  /// No description provided for @appearanceHpPair.
  ///
  /// In en, this message translates to:
  /// **'Received HP: {current} / {maximum}'**
  String appearanceHpPair(String current, String maximum);

  /// No description provided for @appearanceHpAboveMax.
  ///
  /// In en, this message translates to:
  /// **'Received HP exceeds the received maximum; raw ratio is not capped.'**
  String get appearanceHpAboveMax;

  /// No description provided for @appearanceRank.
  ///
  /// In en, this message translates to:
  /// **'Rank: {name}'**
  String appearanceRank(String name);

  /// No description provided for @appearanceLevel.
  ///
  /// In en, this message translates to:
  /// **'Level: {value}'**
  String appearanceLevel(String value);

  /// No description provided for @appearanceConquerorLevel.
  ///
  /// In en, this message translates to:
  /// **'Conqueror level: {value}'**
  String appearanceConquerorLevel(String value);

  /// No description provided for @appearanceGuild.
  ///
  /// In en, this message translates to:
  /// **'Guild: {name}'**
  String appearanceGuild(String name);

  /// No description provided for @appearancePosition.
  ///
  /// In en, this message translates to:
  /// **'Received position: X {x} · Y {y} · Z {z}'**
  String appearancePosition(String x, String y, String z);

  /// Exact grade names from the reviewed Aion2pedia catalogue; external labels, not packet strings.
  ///
  /// In en, this message translates to:
  /// **'{grade, select, g1{Supreme Commander} g2{Commander} g3{Marshal} g4{General} g5{5-Star Officer} g6{4-Star Officer} g7{3-Star Officer} g8{2-Star Officer} g9{1-Star Officer} g10{First-Class Soldier} g11{Second-Class Soldier} g12{Third-Class Soldier} g13{Fourth-Class Soldier} g14{Fifth-Class Soldier} g15{Sixth-Class Soldier} g16{Seventh-Class Soldier} g17{Eighth-Class Soldier} g18{Ninth-Class Soldier} g19{Trainee} other{Unknown rank}}'**
  String appearanceRankName(String grade);

  /// No description provided for @viewMode.
  ///
  /// In en, this message translates to:
  /// **'Display mode'**
  String get viewMode;

  /// No description provided for @viewFarm.
  ///
  /// In en, this message translates to:
  /// **'Farm'**
  String get viewFarm;

  /// No description provided for @viewRaid.
  ///
  /// In en, this message translates to:
  /// **'Raid'**
  String get viewRaid;

  /// No description provided for @viewWatch.
  ///
  /// In en, this message translates to:
  /// **'Watch'**
  String get viewWatch;

  /// No description provided for @viewExpand.
  ///
  /// In en, this message translates to:
  /// **'Show player cards'**
  String get viewExpand;

  /// No description provided for @viewModeError.
  ///
  /// In en, this message translates to:
  /// **'Could not resize the window. Try again.'**
  String get viewModeError;

  /// No description provided for @displayedPlayersCompact.
  ///
  /// In en, this message translates to:
  /// **'{count} displayed'**
  String displayedPlayersCompact(int count);

  /// No description provided for @trackedPlayers.
  ///
  /// In en, this message translates to:
  /// **'{count} tracked'**
  String trackedPlayers(int count);

  /// No description provided for @compactObservationNotice.
  ///
  /// In en, this message translates to:
  /// **'Nearby contacts received, not a zone census. Newest detections first; an empty list does not mean the area is empty.'**
  String get compactObservationNotice;

  /// No description provided for @viewInformation.
  ///
  /// In en, this message translates to:
  /// **'About tracked contacts'**
  String get viewInformation;

  /// No description provided for @networkAuto.
  ///
  /// In en, this message translates to:
  /// **'Auto'**
  String get networkAuto;

  /// No description provided for @networkAutoDetecting.
  ///
  /// In en, this message translates to:
  /// **'Finding network interface…'**
  String get networkAutoDetecting;

  /// No description provided for @networkAutoNoMatch.
  ///
  /// In en, this message translates to:
  /// **'No matching interface. Choose one in the network menu.'**
  String get networkAutoNoMatch;

  /// No description provided for @networkAutoAmbiguous.
  ///
  /// In en, this message translates to:
  /// **'Multiple interfaces match. Choose one in the network menu.'**
  String get networkAutoAmbiguous;

  /// No description provided for @statusReconnecting.
  ///
  /// In en, this message translates to:
  /// **'Reconnecting…'**
  String get statusReconnecting;

  /// No description provided for @errorAionFormat.
  ///
  /// In en, this message translates to:
  /// **'Capture stopped: this game format requires an update.'**
  String get errorAionFormat;

  /// No description provided for @positionTest.
  ///
  /// In en, this message translates to:
  /// **'Position test'**
  String get positionTest;

  /// No description provided for @positionTestError.
  ///
  /// In en, this message translates to:
  /// **'Could not open the position test.'**
  String get positionTestError;

  /// No description provided for @distanceEstimate.
  ///
  /// In en, this message translates to:
  /// **'≈{value}m'**
  String distanceEstimate(String value);

  /// No description provided for @distanceUnknown.
  ///
  /// In en, this message translates to:
  /// **'—m'**
  String get distanceUnknown;

  /// No description provided for @distanceRecent.
  ///
  /// In en, this message translates to:
  /// **'Recent points.'**
  String get distanceRecent;

  /// No description provided for @distanceOld.
  ///
  /// In en, this message translates to:
  /// **'* Old points.'**
  String get distanceOld;

  /// No description provided for @distanceUnavailable.
  ///
  /// In en, this message translates to:
  /// **'Distance unavailable.'**
  String get distanceUnavailable;

  /// No description provided for @distanceFeedExpired.
  ///
  /// In en, this message translates to:
  /// **'Position feed has not updated for over 3 s.'**
  String get distanceFeedExpired;

  /// No description provided for @distanceAges.
  ///
  /// In en, this message translates to:
  /// **'Own age: {own} s · contact: {contact} s'**
  String distanceAges(String own, String contact);

  /// No description provided for @distanceSources.
  ///
  /// In en, this message translates to:
  /// **'Own source: {own} · contact: {contact}'**
  String distanceSources(String own, String contact);

  /// No description provided for @distanceNotice.
  ///
  /// In en, this message translates to:
  /// **'Distance between the last received points. ≈: 100 units/m conversion not locally calibrated.'**
  String get distanceNotice;

  /// No description provided for @pvpHistory.
  ///
  /// In en, this message translates to:
  /// **'PvP history'**
  String get pvpHistory;

  /// No description provided for @pvpEmpty.
  ///
  /// In en, this message translates to:
  /// **'No PvP encounters observed.'**
  String get pvpEmpty;

  /// No description provided for @pvpIncoming.
  ///
  /// In en, this message translates to:
  /// **'Incoming'**
  String get pvpIncoming;

  /// No description provided for @pvpOutgoing.
  ///
  /// In en, this message translates to:
  /// **'Outgoing'**
  String get pvpOutgoing;

  /// No description provided for @pvpVersus.
  ///
  /// In en, this message translates to:
  /// **'VS Me · {name}'**
  String pvpVersus(String name);

  /// No description provided for @pvpOngoing.
  ///
  /// In en, this message translates to:
  /// **'Ongoing'**
  String get pvpOngoing;

  /// No description provided for @pvpOwnZero.
  ///
  /// In en, this message translates to:
  /// **'☠ Me · 0 HP'**
  String get pvpOwnZero;

  /// No description provided for @pvpOpponentZero.
  ///
  /// In en, this message translates to:
  /// **'☠ Opponent · 0 HP'**
  String get pvpOpponentZero;

  /// No description provided for @pvpUnfinished.
  ///
  /// In en, this message translates to:
  /// **'Unfinished'**
  String get pvpUnfinished;
}

class _AppLocalizationsDelegate extends LocalizationsDelegate<AppLocalizations> {
  const _AppLocalizationsDelegate();

  @override
  Future<AppLocalizations> load(Locale locale) {
    return SynchronousFuture<AppLocalizations>(lookupAppLocalizations(locale));
  }

  @override
  bool isSupported(Locale locale) => <String>['en', 'fr'].contains(locale.languageCode);

  @override
  bool shouldReload(_AppLocalizationsDelegate old) => false;
}

AppLocalizations lookupAppLocalizations(Locale locale) {


  // Lookup logic when only language code is specified.
  switch (locale.languageCode) {
    case 'en': return AppLocalizationsEn();
    case 'fr': return AppLocalizationsFr();
  }

  throw FlutterError(
    'AppLocalizations.delegate failed to load unsupported locale "$locale". This is likely '
    'an issue with the localizations generation tool. Please file an issue '
    'on GitHub with a reproducible sample app and the gen-l10n configuration '
    'that was used.'
  );
}
