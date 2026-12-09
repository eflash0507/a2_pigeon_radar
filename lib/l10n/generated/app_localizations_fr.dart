// ignore: unused_import
import 'package:intl/intl.dart' as intl;
import 'app_localizations.dart';

// ignore_for_file: type=lint

/// The translations for French (`fr`).
class AppLocalizationsFr extends AppLocalizations {
  AppLocalizationsFr([String locale = 'fr']) : super(locale);

  @override
  String get appTitle => 'A2 pigeon radar';

  @override
  String get networkAdapter => 'Interface réseau';

  @override
  String get noAdapters => 'Aucune interface disponible';

  @override
  String get start => 'Démarrer';

  @override
  String get stop => 'Arrêter';

  @override
  String get retry => 'Réessayer';

  @override
  String get emptyPlayers => 'Aucun joueur affiché';

  @override
  String get observationNotice => 'Jusqu’à dix joueurs suivis par faction, les derniers détectés en premier. Une liste vide ne signifie pas que la zone est vide.';

  @override
  String get statusIdle => 'Prêt';

  @override
  String get statusInitializing => 'Initialisation…';

  @override
  String get statusWaiting => 'En attente du trafic du jeu…';

  @override
  String get statusSyncing => 'Synchronisation…';

  @override
  String get statusCapturing => 'Capture active';

  @override
  String get statusStopped => 'Arrêté';

  @override
  String get errorNpcap => 'Npcap est indisponible. Vérifiez son installation, puis réessayez.';

  @override
  String get errorPermission => 'L’accès à la capture a été refusé. Vérifiez les autorisations Npcap, puis réessayez.';

  @override
  String get errorDevice => 'Cette interface est indisponible. Choisissez-en une autre ou réessayez.';

  @override
  String get errorPython => 'Le moteur Python de l’application est indisponible ou incompatible. Réinstallez A2 pigeon radar.';

  @override
  String get errorBackend => 'Le service de capture local manque dans le dossier de l’application.';

  @override
  String get errorDecoder => 'Les fichiers du décodeur ne correspondent pas à cette version.';

  @override
  String get errorProtocol => 'Le service de capture a envoyé un message non pris en charge. La liste a été vidée.';

  @override
  String get errorStream => 'La synchronisation de capture a été perdue. La liste a été vidée ; réessayez.';

  @override
  String get errorCapacity => 'La limite de capture a été atteinte. La liste a été vidée ; réessayez.';

  @override
  String get errorTimeout => 'Le service de capture ne répond pas. Réessayez.';

  @override
  String get errorCapture => 'La capture a été interrompue. La liste a été vidée ; réessayez.';

  @override
  String get factionElyos => 'Ely';

  @override
  String get factionAsmodian => 'Asmo';

  @override
  String get factionUnknown => 'Faction inconnue';

  @override
  String get classGladiator => 'Gladiateur';

  @override
  String get classTemplar => 'Templier';

  @override
  String get classRanger => 'Rôdeur';

  @override
  String get classAssassin => 'Assassin';

  @override
  String get classElementalist => 'Spiritualiste';

  @override
  String get classSorcerer => 'Sorcier';

  @override
  String get classCleric => 'Clerc';

  @override
  String get classChanter => 'Aède';

  @override
  String get classFighter => 'Pugiliste';

  @override
  String get classUnknown => 'Classe inconnue';

  @override
  String displayedPlayers(int count) {
    String _temp0 = intl.Intl.pluralLogic(
      count,
      locale: localeName,
      other: '$count joueurs affichés',
      one: '1 joueur affiché',
      zero: '0 joueur affiché',
    );
    return '$_temp0';
  }

  @override
  String opposingFaction(String faction) {
    return 'Faction adverse — $faction';
  }

  @override
  String ownFaction(String faction) {
    return 'Ma faction — $faction';
  }

  @override
  String get factionElyosPlural => 'Élyséens';

  @override
  String get factionAsmodiansPlural => 'Asmodiens';

  @override
  String groupCount(int count, int limit) {
    return '$count/$limit';
  }

  @override
  String muteFactionSound(String faction) {
    return 'Couper le son $faction';
  }

  @override
  String enableFactionSound(String faction) {
    return 'Activer le son $faction';
  }

  @override
  String factionSound(String faction) {
    return 'Son $faction';
  }

  @override
  String get soundEnabled => 'Activé';

  @override
  String get soundDisabled => 'Désactivé';
}
