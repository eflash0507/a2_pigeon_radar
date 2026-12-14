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
  String get windowOpacity => 'Opacité de la fenêtre';

  @override
  String windowOpacityValue(int percent) {
    return 'Opacité : $percent %';
  }

  @override
  String get windowOpacityError => 'Impossible de modifier l’opacité. Réessayez avec le curseur.';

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
  String get observationNotice => 'Jusqu’à dix joueurs affichés par faction, les derniers détectés en premier. Une liste vide ne signifie pas que la zone est vide.';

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
  String groupCountDescription(int displayed, int total, int limit) {
    return '$displayed affichés · $total suivis. Jusqu’à $limit lignes par faction.';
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

  @override
  String get appearanceAt => 'à l’apparition';

  @override
  String get appearanceFlying => 'En vol à l’apparition';

  @override
  String get appearanceFlightUnknown => 'Vol non confirmé à l’apparition';

  @override
  String get appearanceInCombat => 'Marqueur combat à l’apparition';

  @override
  String get appearanceOutOfCombat => 'Marqueur hors combat à l’apparition';

  @override
  String get appearanceCombatUnknown => 'État de combat inconnu à l’apparition';

  @override
  String get activityFlying => 'En vol — dernier état reçu';

  @override
  String get activityNotFlying => 'Vol non signalé — dernier état reçu';

  @override
  String get activityFlightUnknown => 'État de vol inconnu — dernier état reçu';

  @override
  String get activityInCombat => 'Marqueur combat — dernier état reçu';

  @override
  String get activityOutOfCombat => 'Marqueur hors combat — dernier état reçu';

  @override
  String get activityCombatUnknown => 'État de combat inconnu — dernier état reçu';

  @override
  String get healthNotice => 'PV — dernier état reçu';

  @override
  String get healthPercentageNotice => 'Pourcentage calculé avec les derniers PV et PV max reçus.';

  @override
  String get healthMaximumUnavailable => 'PV max reçus inconnus ou nuls : pourcentage indisponible.';

  @override
  String get healthCurrentUnknown => 'PV reçus inconnus : pourcentage indisponible.';

  @override
  String get healthInconsistent => 'PV reçus supérieurs au dernier maximum reçu : pourcentage indisponible.';

  @override
  String get appearanceNotice => 'Données reçues à l’apparition, pas un suivi en continu.';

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
  String get appearanceBuffsNotice => 'Buffs uniquement à l’apparition, hors débuffs et passifs. — si la liste ou un type d’effet est inconnu.';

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
    return 'PV $value';
  }

  @override
  String appearanceHpPair(String current, String maximum) {
    return 'PV reçus : $current / $maximum';
  }

  @override
  String get appearanceHpAboveMax => 'Les PV reçus dépassent le maximum reçu ; ratio brut non écrêté.';

  @override
  String appearanceRank(String name) {
    return 'Grade : $name';
  }

  @override
  String appearanceLevel(String value) {
    return 'Niveau : $value';
  }

  @override
  String appearanceConquerorLevel(String value) {
    return 'Niveau conquérant : $value';
  }

  @override
  String appearanceGuild(String name) {
    return 'Guilde : $name';
  }

  @override
  String appearancePosition(String x, String y, String z) {
    return 'Position reçue : X $x · Y $y · Z $z';
  }

  @override
  String appearanceRankName(String grade) {
    String _temp0 = intl.Intl.selectLogic(
      grade,
      {
        'g1': 'Commandant suprême',
        'g2': 'Commandant général',
        'g3': 'Général en chef',
        'g4': 'Général',
        'g5': 'Officier 5 étoiles',
        'g6': 'Officier 4 étoiles',
        'g7': 'Officier 3 étoiles',
        'g8': 'Officier 2 étoiles',
        'g9': 'Officier 1 étoile',
        'g10': 'Soldat de 1re classe',
        'g11': 'Soldat de 2e classe',
        'g12': 'Soldat de 3e classe',
        'g13': 'Soldat de 4e classe',
        'g14': 'Soldat de 5e classe',
        'g15': 'Soldat de 6e classe',
        'g16': 'Soldat de 7e classe',
        'g17': 'Soldat de 8e classe',
        'g18': 'Soldat de 9e classe',
        'g19': 'Nouvelle recrue',
        'other': 'Grade inconnu',
      },
    );
    return '$_temp0';
  }

  @override
  String get viewMode => 'Mode d’affichage';

  @override
  String get viewFarm => 'Farm';

  @override
  String get viewRaid => 'Raid';

  @override
  String get viewWatch => 'Veille';

  @override
  String get viewExpand => 'Afficher les fiches';

  @override
  String get viewModeError => 'Impossible de redimensionner la fenêtre. Réessayez.';

  @override
  String displayedPlayersCompact(int count) {
    return '$count affichés';
  }

  @override
  String trackedPlayers(int count) {
    return '$count suivis';
  }

  @override
  String get compactObservationNotice => 'Contacts reçus à proximité, pas un recensement de zone. Derniers détectés en premier ; une liste vide ne signifie pas que la zone est vide.';

  @override
  String get viewInformation => 'À propos des contacts suivis';

  @override
  String get networkAuto => 'Auto';

  @override
  String get networkAutoDetecting => 'Recherche de l’interface…';

  @override
  String get networkAutoNoMatch => 'Interface non trouvée. Choisissez-la dans le menu réseau.';

  @override
  String get networkAutoAmbiguous => 'Plusieurs interfaces correspondent. Choisissez-la dans le menu réseau.';

  @override
  String get statusReconnecting => 'Reconnexion…';

  @override
  String get errorAionFormat => 'Capture arrêtée : ce format de jeu nécessite une mise à jour.';

  @override
  String get positionTest => 'Test position';

  @override
  String get positionTestError => 'Impossible d’ouvrir le test position.';

  @override
  String distanceEstimate(String value) {
    return '≈${value}m';
  }

  @override
  String get distanceUnknown => '—m';

  @override
  String get distanceRecent => 'Points récents.';

  @override
  String get distanceOld => '* Points anciens.';

  @override
  String get distanceUnavailable => 'Distance indisponible.';

  @override
  String get distanceFeedExpired => 'Flux de positions non actualisé depuis plus de 3 s.';

  @override
  String distanceAges(String own, String contact) {
    return 'Âge soi : $own s · contact : $contact s';
  }

  @override
  String distanceSources(String own, String contact) {
    return 'Source soi : $own · contact : $contact';
  }

  @override
  String get distanceNotice => 'Distance entre les derniers points reçus. ≈ : conversion 100 unités/m non calibrée localement.';

  @override
  String get pvpHistory => 'Historique PvP';

  @override
  String get pvpEmpty => 'Aucun échange PvP observé.';

  @override
  String get pvpIncoming => 'Entrant';

  @override
  String get pvpOutgoing => 'Sortant';

  @override
  String pvpVersus(String name) {
    return 'VS Moi · $name';
  }

  @override
  String get pvpOngoing => 'En cours';

  @override
  String get pvpOwnZero => '☠ Moi · 0 PV';

  @override
  String get pvpOpponentZero => '☠ Adversaire · 0 PV';

  @override
  String get pvpUnfinished => 'Inachevé';
}
