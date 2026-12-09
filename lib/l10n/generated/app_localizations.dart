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
  /// **'Up to ten tracked players per faction, newest detections first. An empty list does not mean the area is empty.'**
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
