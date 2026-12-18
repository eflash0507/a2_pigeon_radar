<img src="assets/branding/logo.png" alt="Logo A2 pigeon radar" width="96">

# A2 pigeon radar

**Un petit compagnon de farm pour Aion 2.**

L’idée est simple : surveiller les joueurs qui apparaissent dans le trafic reçu par le jeu, avec un son pour éviter de rester le nez sur la liste. Une fenêtre dans un coin de l’écran, un coup d’œil, et on retourne taper des mobs.

C’est un projet perso porté par **Eflash Solution**, encore en bêta, pensé pour le farm et les raids dans les Abysses.

**Bêta 0.3.3 · Windows 10/11 x64 · Interface FR/EN · Projet indépendant de NCSOFT**

## Télécharger et jouer

**[Télécharger A2_pigeon_radar_Setup_0.3.3_x64.exe](A2_pigeon_radar_Setup_0.3.3_x64.exe?raw=1)**

Télécharge **uniquement cet installateur**, placé à la racine du dépôt, puis ouvre-le. Si GitHub affiche la page du fichier, clique sur **Download raw file**. Pas besoin de **Code → Download ZIP**, de compiler les sources, ni d’installer Python, Flutter ou Wireshark.

**Tu utilises la 0.3.2, la 0.3.1, la 0.3.0 ou la 0.2.0 ?** Ferme le radar, lance le nouveau setup et garde le dossier proposé pour mettre à niveau l’installation existante, sans désinstallation manuelle. Npcap et Visual C++ déjà compatibles restent en place.

## 0.3.3 · Camps dans les Abysses

Le radar corrige l’inversion des deux listes quand les camps changent de numéro. Pour un personnage **Asmo**, le bloc **Asmo** regroupe tes alliés et le bloc **Ély** tes adversaires. Les alertes sonores et l’historique PvP suivent ce classement. Hors Abysses, rien ne change.

- **Première utilisation ou changement de serveur** — Clique sur **Démarrer** avant de connecter ton personnage. Le radar mémorise le numéro de ton serveur d’origine dès qu’il reçoit ton identité.
- **Parties suivantes** — Tu peux démarrer directement dans les Abysses. Le radar détermine ton camp dès qu’une apparition fournit les informations nécessaires.

Tant que le camp est inconnu ou que les informations se contredisent, les contacts concernés restent hors des deux listes et ne déclenchent aucune alerte. Quand le classement devient possible, les fiches déjà présentes sont mises à jour sans rejouer les sons.

## Correctifs conservés de la 0.3.2

- **CP et GS en saison 2** — Les fiches affichent de nouveau les valeurs reçues à l’apparition du joueur. Le format de la saison 1 reste pris en charge.
- **Distances en Farm et Raid** — La fiche reprend la mesure du même joueur dans **Test distance**, même si les deux lecteurs ont reçu son apparition avec un léger décalage. Par exemple, 58,9 m dans le tableau s’affiche `≈59m` sur la fiche.

## Suivi de position

La distance 3D utilise les derniers points connus. Pour suivre tes déplacements horizontaux à partir de la minicarte, active le suivi XY facultatif.

1. Clique sur **Démarrer**, puis sur la cible à droite du mode pour ouvrir **Test distance**.
2. Clique sur **Minicarte…** et encadre le disque visible du jeu. Laisse la minicarte dégagée.
3. Déplace-toi en changeant de direction jusqu’à **XY 3/3**. Les trois repères se prennent automatiquement. Tu peux ensuite fermer **Test distance** sans interrompre le suivi.

Si tu changes de zone, de zoom ou de position de fenêtre, encadre à nouveau la minicarte. **Arrêter XY** revient au calcul 3D. Si l’image est inutilisable, le radar revient aux points 3D disponibles.

Les mètres sont approximatifs. Une étoile signale des points anciens. Un tiret indique qu’une position manque ou que la mesure ne peut pas être reliée à la fiche avec certitude. Les flèches indiquent un écart de hauteur estimé supérieur à 2 m lorsque les deux altitudes sont récentes.

## Historique et détails

- **Historique PvP** — Clique sur l’horloge à côté du sélecteur de vue en Farm, Raid ou Veille. Tu retrouves les **50 dernières rencontres de la session**. Chaque ligne conserve la fiche de l’Ély au premier échange direct avec ton personnage. Le survol de cette fiche n’ouvre aucune bulle de détails.
- **Infobulle externe** — En Farm et Raid, survole une fiche de la liste pour lire les détails à gauche du radar. Si la place manque, la bulle peut passer à droite.

Dans l’historique, **Entrant** ou **Sortant** indique le sens du premier échange observé. **Moi · 0 PV** ou **Adversaire · 0 PV** indique le premier passage à zéro observé pendant le suivi, sans attribuer le coup fatal. Après **3 minutes sans nouvel échange direct** ou si le suivi est interrompu, une rencontre encore en cours passe à **Inachevé**. Fermer le radar efface l’historique.

## Fiches, vues et alertes

- Des fiches avec nom et classe, icône du grade PVP, CP, GS, PV et compteur de buffs. Le survol donne les détails disponibles : niveaux, guilde, PV exacts et position reçue.
- Les PV et les indicateurs de vol/combat suivent les notifications reçues. Une courte pulsation signale l’activation connue du vol ou du combat.
- Trois vues : **Farm**, **Raid** et **Veille**, avec les totaux de contacts suivis par faction.
- Un curseur d’opacité de **30 à 100 %**, réglé à **70 %** au démarrage.

Le **double bip aigu** signale un Ély et le **bip grave** un Asmo. Chaque son se coupe séparément. L’affichage est prévu pour un personnage **Asmo**. Un contact ou un son ne garantit pas que le joueur est attaquable.

## Installer ou mettre à jour

Il faut Windows **64 bits**, des droits administrateur pour le setup et Npcap pour capturer. Les essais ont été faits sous Windows 11 ; Windows 10 n’a pas été testé séparément.

1. Lance `A2_pigeon_radar_Setup_0.3.3_x64.exe` et accepte la demande de droits Windows.
2. Garde le dossier proposé : `C:\Program Files\A2 pigeon radar` par défaut, ou celui de ton installation précédente pour la mettre à jour.
3. Le setup copie l’application et son Python privé. Il installe Visual C++ automatiquement seulement si la version présente ne suffit pas.
4. Si Npcap est utilisable, il est conservé. Sinon, ouvre le [site officiel proposé](https://npcap.com/#download), télécharge et installe Npcap, puis reviens au setup et clique sur **Revérifier**.
5. Termine et ouvre **A2 pigeon radar** depuis le menu Démarrer.

Npcap n’est ni inclus ni téléchargé automatiquement. Tu peux terminer le setup sans lui, mais la capture ne fonctionnera pas tant qu’il manque. Le contrôle final énumère les interfaces réseau sans lancer de capture. Un éventuel redémarrage demandé par Visual C++ est signalé, jamais forcé.

Le setup est **non signé** : Windows peut afficher « Éditeur inconnu ». Le nom Eflash Solution dans les propriétés du fichier ne remplace pas une signature numérique.

<details>
<summary>Vérifier le fichier téléchargé</summary>

Le fichier de la **0.3.3** pèse **83 668 111 octets**.

SHA-256 :

```text
60940e28136c51303f7954f4b563ed1662c742efada0616bde2e2001e6d84ade
```

Depuis le dossier du fichier, dans PowerShell :

```powershell
Get-FileHash .\A2_pigeon_radar_Setup_0.3.3_x64.exe -Algorithm SHA256
```

L’empreinte permet de comparer ton fichier avec celui publié ; ce n’est pas une signature d’éditeur.

</details>

## Choisir la bonne carte réseau et démarrer

Le radar s’ouvre en Farm avec une liste vide. Pour choisir ta carte manuellement, repère la **description du matériel** dans le menu réseau. Elle peut différer du nom « Ethernet » ou « Wi-Fi » affiché par Windows.

1. Appuie sur **Win + R**, saisis `ncpa.cpl` et valide.
2. Repère la connexion utilisée pour jouer : Wi-Fi sans câble, Ethernet avec un câble. Écarte les connexions déconnectées.
3. Ouvre ses **Propriétés** et relève le matériel sous « Connexion en utilisant » / « Se connecter en utilisant ». Exemple : « Realtek Gaming 2.5GbE Family Controller » est la description recherchée ; « Ethernet 3 » est seulement le nom Windows.
4. Dans le radar, clique sur l’icône des réglages réseau en haut, à gauche de Réduire, puis choisis cette description. Survole une ligne trop longue pour lire son nom complet.
5. Garde le jeu connecté et clique sur **Démarrer**. En Farm, le bouton est en bas ; en Raid/Veille, il est dans l’en-tête compact. Le statut passe par l’attente et la synchronisation, puis **Capture active** lorsqu’un flux compatible est reconnu.

Tu peux aussi afficher la correspondance avec cette commande PowerShell, sans modifier de réglage :

```powershell
Get-NetAdapter | Format-List Name, InterfaceDescription, Status
```

Compare `InterfaceDescription` avec la liste du radar. `Name` est le nom Windows ; `Status: Up` indique une interface active, mais plusieurs peuvent l’être en même temps.

**Avec un VPN**, connecte-le d’abord. Si le jeu passe dans le tunnel, sélectionne l’interface virtuelle correspondante, par exemple NordLynx Tunnel. S’il en est exclu, garde la carte physique utilisée. Bluetooth, loopback et WAN Miniport ne sont pas un choix par défaut pour une connexion classique.

**Capture active avec zéro joueur ne signifie pas que la carte est mauvaise.** Des joueurs ont pu apparaître avant le démarrage. Pour en manquer moins, démarre avant leur arrivée ou avant d’entrer dans la zone. La capture ne reconstitue pas le passé.

Si le radar reste en attente ou en synchronisation, clique sur **Arrêter**, attends la fin de l’arrêt, puis essaie l’autre interface correspondant à ta connexion. Deux cartes peuvent avoir la même description ; dans ce cas, teste séparément les deux entrées. Ne change pas de carte pendant la capture.

## Choisir sa vue

| Vue | Pour quoi faire | Affichage |
|---|---|---|
| **Farm**, par défaut | Garder une petite fenêtre pendant le farm | Deux listes verticales, jusqu’à **10 joueurs par faction** |
| **Raid** | Voir davantage de monde d’un coup d’œil | Ely à gauche, Asmo à droite, jusqu’à **16 joueurs par faction** ; huit lignes de deux lorsque la largeur le permet |
| **Veille** | Garder les alertes et les compteurs avec peu de place | Bandeau avec totaux suivis et sons, sans fiches ; dépliage vers Farm |

Changer de vue garde la capture en cours, les contacts, les sons et l’opacité. Sur un petit écran ou avec du texte agrandi, le défilement permet d’accéder au reste. Raid peut alors passer à une colonne par faction.

Les derniers détectés arrivent en premier. Au-delà du plafond visuel, les autres contacts restent suivis : une place libérée peut donc faire revenir une fiche déjà connue. `10/24` en Farm ou `16/24` en Raid signifie **24 contacts suivis**, dont 10 ou 16 affichés. Veille montre directement les totaux. La couleur reste habituelle jusqu’à 10 suivis, verte de 11 à 30, rouge au-delà.

**Ce n’est pas le nombre total de joueurs de la zone.** Une liste vide ne veut pas dire que tu es seul. Un silence ne retire pas un contact sur un simple délai ; un décès ne vaut pas forcément disparition.

### Lire les fiches

Le nom est accompagné des PV, en rouge gras lorsqu’ils sont connus. Les épées cyan représentent le **CP**, arrondi en milliers ; le casque représente le **GS**. L’icône de classe est à gauche, celle du grade PVP à droite. Les valeurs exactes et les autres détails disponibles se lisent au survol.

**Le CP, le GS, le grade, les buffs et les coordonnées de l’infobulle correspondent à l’apparition.** La distance sur la fiche peut évoluer ensuite. « X buffs » exclut les débuffs et les passifs selon le catalogue communautaire embarqué. Si la liste est incomplète ou un type non résolu, `— buffs` remplace le total. Cette classification n’est pas encore vérifiée directement dans le client Global.

Les **PV et leur maximum** suivent les dernières notifications reçues. Si le maximum manque ou devient incohérent, la fiche montre les PV bruts connus ; une inconnue reste « — ». Il n’y a pas de cadence d’actualisation garantie.

L’**avion cyan** indique le vol, le **personnage rouge** le combat et le **bouclier blanc** un état explicitement hors combat. Un état inconnu retire le symbole. La pulsation est brève, uniquement lors d’une activation connue ; elle n’indique pas un sprint aérien. Le survol précise « dernier état reçu » : sans nouvelle notification, l’état réel peut avoir changé.

### Sons, opacité et fermeture

Le haut-parleur devant chaque compteur coupe ou réactive le son de cette faction. Les contacts restent suivis. Une actualisation ordinaire ne sonne pas ; un retrait suivi d’une nouvelle apparition peut sonner. Réactiver ne rejoue pas les arrivées passées. Lors d’une rafale, le nouveau son remplace celui en cours ; le volume se règle dans Windows.

Le curseur règle l’opacité de **30 à 100 % par pas de 5 points** : à gauche plus transparent, à droite plus opaque. Il agit sur toute la fenêtre, textes et icônes inclus. Les clics ne traversent pas vers le jeu.

Les choix restent pendant Arrêter/Démarrer et Réessayer. À la prochaine ouverture complète : **Farm, 70 % et les deux sons activés**. Rien n’est enregistré sur disque pour ces préférences.

Fais glisser la barre du titre pour déplacer la fenêtre. **Arrêter** ferme la capture et vide les contacts ; fermer la fenêtre arrête aussi son moteur local.

## Réglages du jeu et portée observée

Pour voir plus loin, règle ces deux options dans les paramètres graphiques d’Aion 2.

- Mets **Qualité de la distance d’affichage** au maximum.
- Mets **Qualité du combat à grande échelle** au maximum.

Lors du test en jeu, la portée observée est passée d’environ **30 m à 60 m** en changeant ces deux réglages. La mise à jour du radar seule ne garantit ni ce gain ni une détection avant la minicarte. Le radar dépend toujours des messages envoyés au client et compris par le décodeur.

**Retour sur PC de bureau (Core i5-10500, RTX 3070, 32 Go de RAM)** — Avec les deux options au maximum, cette configuration a montré ses limites uniquement en **raid PvP ou en siège**.

## Ce qui arrive sur ton PC

| Composant | Installation et rôle |
|---|---|
| **A2 pigeon radar** | Application, moteur Flutter, bibliothèques, images, sons et désinstalleur dans le dossier choisi ; raccourci du menu Démarrer et entrée de désinstallation Windows |
| **Python 3.13.17 x64** | Runtime privé sous `runtime\python`, avec les scripts locaux dans `backend`. Ne remplace pas ton Python, ne change pas le PATH global et n’installe pas pip |
| **Position** | Tcl/Tk, NumPy, OpenCV, MSS et Pillow sont fournis avec le moteur de position |
| **Visual C++ x64 14.44.35211.0** | Redistributable officiel inclus et installé si nécessaire ; une version compatible plus récente est conservée. Composant partagé avec d’autres applications |
| **Npcap** | Pilote système installé séparément avec son installateur officiel. Ni inclus ni téléchargé automatiquement ; une installation utilisable est réemployée sans changer ses réglages |
| **Journaux d’installation** | Journaux techniques du setup dans le dossier temporaire Windows ; les prérequis peuvent laisser les leurs. Ils peuvent contenir des chemins locaux et des informations sur les composants |

Le radar n’ajoute ni démarrage automatique, ni tâche planifiée, ni service Windows permanent propre à l’application, ni règle de pare-feu. Npcap reste un pilote distinct : fermer le radar arrête notre capture, sans désinstaller le pilote. Inno Setup sert à fabriquer le setup ; son compilateur n’est pas installé chez toi. Versions, sources et empreintes : [manifeste des dépendances](installer/dependencies.lock.json).

Le traitement des contacts et de leurs attributs reste **local**, entre Python et la fenêtre Flutter. Aucun compte, télémétrie, serveur de collecte ou envoi de la liste à Eflash Solution. L’historique PvP reste en mémoire. Pour retrouver ton camp, le radar enregistre uniquement le numéro du dernier serveur confirmé dans `%LOCALAPPDATA%\A2 pigeon radar\origin_server.json`. Ce fichier reste sur ton PC après désinstallation. Le radar ne sauvegarde ni les paquets bruts ni les images de la minicarte. Le suivi de position utilise un fichier temporaire local contenant les noms et les dernières mesures. Le radar le supprime à la fermeture normale. Il peut rester sur disque après une interruption brutale.

Le moteur démarre à l’ouverture pour vérifier les dépendances et lister les interfaces. **La capture commence seulement après Démarrer**, sur l’interface choisie, avec le filtre `tcp port 13328`. Ce filtre vise un port ; ce n’est pas une identification exclusive du processus Aion 2.

Le radar ne lit pas la mémoire du jeu, ne modifie pas ses fichiers, n’injecte pas de paquets et ne joue aucune action à ta place. Les icônes sont embarquées. Il ne télécharge ni mise à jour ni ressources en arrière-plan ; ouvrir le site Npcap reste une action séparée dans ton navigateur.

## Si quelque chose coince

| Ce que tu vois | À vérifier |
|---|---|
| **Aucune interface / Npcap indisponible** | Installe Npcap, puis utilise Revérifier dans le setup ou relance le radar |
| **Accès à la capture refusé** | Vérifie les permissions Npcap. S’il est réservé aux administrateurs, le radar peut nécessiter un lancement avec ces droits |
| **En attente / Synchronisation qui dure** | Vérifie le trafic du jeu et l’interface choisie, notamment avec un VPN. Arrête avant d’en sélectionner une autre |
| **Capture active, mais aucun joueur** | Des apparitions peuvent avoir précédé le démarrage, ou ne pas être décodées ; ce statut ne garantit pas une liste complète |
| **Python ou fichiers manquants** | Réinstalle le paquet complet : copier seulement l’EXE ne suffit pas |
| **Pas de son** | Vérifie le haut-parleur de la faction, le volume et la sortie Windows. Une actualisation d’un contact présent reste silencieuse |
| **Fenêtre cachée par le jeu** | Le plein écran exclusif n’est pas validé ; essaie le mode fenêtré ou sans bordure |

Pour un retour utile : indique la version, Windows, VPN ou non, le statut affiché et ce que tu faisais à ce moment-là.

## Mise à jour, désinstallation et limites

Pour mettre à jour, ferme le radar puis lance le nouveau setup en gardant le dossier existant. Si le radar est encore ouvert, le setup peut demander sa fermeture pour remplacer les fichiers. Il n’y a pas de mise à jour automatique en arrière-plan.

Pour le retirer : **Paramètres Windows → Applications → A2 pigeon radar → Désinstaller**. Le désinstalleur retire les fichiers gérés par le setup, le Python privé et le raccourci. Il conserve **Npcap, Visual C++ et les Python externes**, ainsi que d’éventuels journaux temporaires d’installation.

La **0.3.3** a passé l’analyse Flutter, **228 tests Flutter**, **205 tests Python** et **58 tests de position**. Le correctif des camps a été validé en jeu, puis vérifié sur le paquet avec 12 captures S1 et S2. La mise à niveau depuis la 0.3.2 a été simulée sur une copie isolée. L’installation réelle, la désinstallation et le parcours sur PC vierge restent à vérifier pour ce setup.

Une mise à jour du jeu peut demander une adaptation du décodeur. Le radar ne garantit ni une liste exhaustive, ni une avance sur la minimap, ni d’éviter un gank.

## Pour mettre les mains dedans

L’interface est en Flutter/Dart, la capture et le décodage en Python. Le package source s’appelle `a2_ef_radar` ; le programme distribué est `a2_pigeon_radar.exe`.

Pour compiler : Flutter 3.29 / Dart 3.7, outils C++ Windows de Visual Studio, Python 3.12+ x64 et Npcap. Les dépendances Dart sont épinglées dans `pubspec.lock`.

```powershell
flutter pub get
flutter analyze
flutter test --dart-define=A2_BUNDLED_POSITION=true
python -B -X utf8 -m unittest discover -s backend/tests
flutter build windows --release --no-pub --dart-define=A2_BUNDLED_POSITION=true
```

Les tests UI réutilisent six états anonymisés dans `test/fixtures`. Les tests d’intégration locaux utilisent `A2_RADAR_TEST_RUNTIME` pour le Python privé, `A2_POSITION_STAGE` pour le dossier du paquet de test, `AION_TEST_PCAP` pour la capture de référence et `A2_RADAR_TEST_WORKSPACE` pour les données de test externes. Les tests qui nécessitent des entrées absentes sont ignorés. Les captures réseau et journaux bruts ne sont pas distribués.

Pour fabriquer le setup, utilise PowerShell 7 et `tools/build_installer.ps1` avec `-ISCCPath` vers le compilateur Inno épinglé. Prépare dans `build/installer/downloads` les archives de `installer/dependencies.lock.json`, les quatre fichiers `.whl` et le contenu du MSI Tcl/Tk extrait sous `tcltk/`. Le script vérifie les empreintes. Les sorties restent sous `build/installer`.

Merci aux projets et outils qui rendent cette expérimentation possible. Les illustrations viennent de **NCSOFT** ; leurs sources figurent dans les manifestes des [classes et factions](assets/icons/manifest.json), des [grades](assets/icons/ranks/manifest.json) et des autres ressources embarquées. Les composants tiers conservent leurs licences respectives. A2 pigeon radar est indépendant, sans affiliation ni validation annoncée de NCSOFT.
