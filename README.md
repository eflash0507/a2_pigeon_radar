<img src="assets/branding/logo.png" alt="Logo A2 pigeon radar" width="96">

# A2 pigeon radar

**Un petit compagnon de farm pour Aion 2.**

Le projet part d’une idée simple : avoir un coup d’œil sur les joueurs qui apparaissent dans le trafic reçu par le jeu, avec un son pour éviter de rester le nez sur la liste. Une petite fenêtre dans un coin de l’écran, deux blocs, des noms, et on retourne taper des mobs.

C’est un projet perso porté par **Eflash Solution**, encore en bêta. L’objectif est d’aider à surveiller les arrivées pendant le farm en Abysses. La portée de détection et une éventuelle avance sur la minimap restent à vérifier en jeu.

**Bêta 0.1.2 · Windows 10/11 x64 · Interface FR/EN · Projet indépendant de NCSOFT**

## Télécharger et jouer

**[Télécharger A2_pigeon_radar_Setup_0.1.2_x64.exe](A2_pigeon_radar_Setup_0.1.2_x64.exe?raw=1)**

Pour utiliser le radar, télécharge **uniquement cet installateur**, placé à la racine du dépôt. Puis ouvre-le et suis les [étapes ci-dessous](#installer-la-bêta). Si GitHub affiche la page du fichier, clique sur **Download raw file** (l’icône de téléchargement).

Les dossiers `lib`, `backend`, `windows`, `test` et `tools` sont les sources destinées au développement. Tu n’as pas besoin de **Code → Download ZIP**, de compiler quoi que ce soit, ni de télécharger Python ou Wireshark. **Npcap reste une étape séparée guidée par le setup s’il manque sur ton PC.**

## Ce que ça fait aujourd’hui

- Une fenêtre sombre qui reste au-dessus des autres, déplaçable et redimensionnable, à **70 % d’opacité**.
- Deux blocs de **10 joueurs maximum**, les derniers détectés en premier : **Ely en haut, Asmo en bas**.
- Le nom, une icône et une couleur de classe. Le nom complet et la classe se consultent au survol.
- Un **double bip aigu pour une arrivée dans le bloc Ely**, un **bip grave dans le bloc Asmo**.
- Un bouton haut-parleur devant chaque compteur pour couper ou réactiver le son de ce bloc.
- Un compteur qui commence à zéro ; les contacts sont ajoutés, actualisés ou retirés selon les événements reçus.

La version **0.1.2** corrige la détection des camps dans les Abysses : le camp annoncé prend priorité sur la race du personnage pour la liste et les sons. Un Asmo placé dans le camp opposé peut donc apparaître sous le symbole Ely et déclencher son double bip.

La bêta reste configurée pour un personnage **Asmo**. Elle ne reconnaît pas automatiquement ton propre camp et ne propose pas encore de sélecteur pour l’inverser. Un contact affiché ou un son ne garantit pas que le joueur est attaquable.

## Installer la bêta

Il faut Windows **64 bits**, des droits administrateur pour l’installation et Npcap pour la capture. Les essais Windows ont été faits sur Windows 11 ; Windows 10 n’a pas été testé séparément. Python, Flutter et Wireshark ne sont pas à installer à la main.

1. Lance `A2_pigeon_radar_Setup_0.1.2_x64.exe` et accepte la demande de droits Windows.
2. Vérifie le dossier proposé. Par défaut : `C:\Program Files\A2 pigeon radar`. Une mise à jour reprend le dossier de l’installation existante ; garde-le pour remplacer cette version.
3. Le setup copie l’application et son Python privé. Il installe Visual C++ seulement si la version présente ne suffit pas.
4. Si Npcap est déjà utilisable, il est conservé. Sinon, le setup propose son [site officiel](https://npcap.com/#download) : télécharge et installe Npcap, puis reviens cliquer sur **Revérifier**.
5. Termine et ouvre **A2 pigeon radar** depuis le menu Démarrer.

Tu peux terminer le setup sans Npcap, mais le radar ne pourra pas capturer tant que ce prérequis n’est pas prêt. Le contrôle de fin d’installation énumère les interfaces réseau ; il ne lance aucune capture de jeu. Si Visual C++ demande un redémarrage, le setup te le signale sans redémarrer le PC à ta place.

Le setup de cette bêta est **non signé**. Windows peut donc afficher « Éditeur inconnu », même si ses propriétés indiquent Eflash Solution. Le nom de l’éditeur ne remplace pas une signature numérique.

<details>
<summary>Identifier l’installateur actuel</summary>

Installateur **0.1.2**, avec les commandes audio et le correctif de détection des camps Abysses. Taille : **44 548 283 octets**.

SHA-256 :

```text
7951bb280630c4288343653a806d69639c284ff98624b77cf3ff81c88ff6a174
```

Pour comparer ton fichier, depuis son dossier :

```powershell
Get-FileHash .\A2_pigeon_radar_Setup_0.1.2_x64.exe -Algorithm SHA256
```

Cette empreinte identifie le fichier disponible à la racine ; elle ne constitue pas une signature d’éditeur.

</details>

## Ce qui arrive sur ton PC

| Composant | Ce qui est installé et pourquoi |
|---|---|
| **A2 pigeon radar** | L’EXE, le moteur Flutter, ses bibliothèques, les images et les sons dans le dossier choisi. Un raccourci dans le menu Démarrer et une entrée dans les applications installées de Windows. |
| **Moteur de capture Python** | Les scripts locaux dans `backend`, avec **Python 3.13.17 x64** et sa bibliothèque standard dans `runtime\python`. Ce Python sert au radar ; il ne remplace pas ton Python, n’ajoute pas de PATH global et n’installe pas pip. |
| **Microsoft Visual C++ x64** | Le redistributable **14.44.35211.0** est inclus dans le setup et installé automatiquement si nécessaire. Une version compatible plus récente est conservée. C’est un composant partagé par les applications Windows. |
| **Npcap** | Pilote système de capture réseau, installé séparément avec son installateur officiel. Il n’est **ni embarqué ni téléchargé automatiquement** par le radar. Une installation existante est réutilisée sans changer ses réglages. |
| **Désinstallation et contrôle** | Le désinstalleur et les fichiers de contrôle des dépendances restent dans le dossier du radar. Windows conserve l’entrée nécessaire à sa désinstallation dans le registre. |
| **Journaux d’installation** | Le setup écrit un journal technique dans le dossier temporaire Windows ; les installateurs de prérequis peuvent aussi laisser leurs propres journaux. Ils peuvent contenir des chemins locaux et des informations sur les composants installés. |

Le radar n’ajoute ni lancement automatique à l’ouverture de Windows, ni tâche planifiée, ni service Windows permanent propre à l’application, ni règle de pare-feu. **Npcap reste un pilote système distinct** : fermer le radar arrête notre capture, sans désinstaller ce pilote.

Inno Setup sert à fabriquer l’installateur ; son compilateur n’est pas installé chez toi. Le détail des versions, sources et empreintes est dans le [manifeste des dépendances](installer/dependencies.lock.json).

## Mode d’emploi

### Démarrer une session

1. Ouvre le radar. La liste démarre vide, avec **0 joueur affiché**.
2. Clique sur l’icône de réglages réseau en haut, juste à gauche du bouton Réduire.
3. Choisis la carte en suivant la méthode ci-dessous. **La première ligne cochée n’est pas une détection automatique** : elle peut être incorrecte.
4. Clique sur **Démarrer**, en bas de la fenêtre. Si la liste est longue, fais défiler jusqu’au bouton.
5. L’application attend le trafic, se synchronise, puis affiche **Capture active** lorsqu’un flux est reconnu.

Pour limiter les apparitions manquées, démarre la capture avant l’arrivée de nouveaux joueurs ou avant d’entrer dans la zone à observer. Elle ne reconstitue pas ce qui s’est passé avant son démarrage.

### Choisir la bonne carte réseau

Le nom affiché dans le radar est la **description de l’adaptateur**, pas forcément le raccourci « Ethernet » ou « Wi-Fi » que tu vois dans Windows.

1. Appuie sur **Win + R**, saisis `ncpa.cpl`, puis valide.
2. Repère ta connexion utilisée : **Wi-Fi** si tu joues sans câble, **Ethernet** si tu utilises un câble. Une connexion indiquée comme déconnectée n’est pas celle recherchée.
3. Ouvre ses **Propriétés** et relève le nom du matériel sous « Connexion en utilisant » / « Se connecter en utilisant ». Par exemple, « Realtek Gaming 2.5GbE Family Controller » est une description de carte ; « Ethernet 3 » est seulement son nom Windows.
4. Dans le menu réseau du radar, sélectionne la **description correspondante**. Survole une ligne trop longue pour lire son nom complet. Ne te fie pas à sa position dans la liste.

Si tu préfères lire la correspondance directement, ouvre PowerShell et lance cette commande, qui ne change aucun réglage :

```powershell
Get-NetAdapter | Format-List Name, InterfaceDescription, Status
```

`Name` permet de retrouver la connexion Windows ; `InterfaceDescription` est le nom matériel à comparer avec la liste du radar ; `Status: Up` indique une interface active. **Plusieurs cartes peuvent être actives en même temps**, donc `Up` seul ne suffit pas à choisir.

**Avec un VPN**, connecte-le avant d’ouvrir le radar. Si Aion passe dans le tunnel, l’interface virtuelle peut être la bonne — par exemple « NordLynx Tunnel ». Si le VPN exclut le jeu avec un routage séparé, garde la carte physique utilisée par Aion. Bluetooth, loopback et WAN Miniport ne sont pas un choix par défaut pour une connexion classique.

Pour confirmer, garde le jeu connecté et lance **Démarrer**. Le passage à **Capture active** confirme qu’un flux compatible a été reconnu sur cette interface. **Zéro joueur affiché ne veut pas dire que tu as choisi la mauvaise carte.** Si le radar reste en attente ou en synchronisation, clique sur **Arrêter**, attends la fin de l’arrêt, puis essaie l’autre interface correspondant à ta connexion. Ne change pas de carte pendant la capture.

Cas particulier : deux adaptateurs peuvent avoir exactement la même description. La bêta n’affiche pas leur identifiant complet pour les départager ; teste alors les deux entrées séparément avec la méthode ci-dessus. Il n’y a pas encore de sélection automatique fiable dans ce cas.

### Lire la liste et les sons

Le symbole cyan désigne le bloc **Ely**, le violet le bloc **Asmo**. En Abysses, ils suivent le camp annoncé quand il est reconnu : le symbole Ely peut donc représenter le camp 1 d’un personnage de race Asmo. Survole-les pour voir leur nom. Les arrivées récentes remontent en tête ; au-delà de dix contacts dans un bloc, les plus anciens sont masqués mais restent suivis. Une place libérée peut donc faire réapparaître un contact déjà connu.

Un contact déjà présent ne fait pas biper à chaque actualisation. S’il a été retiré puis apparaît de nouveau, il peut sonner à nouveau. Lors d’arrivées rapprochées, le nouveau son remplace celui en cours : il n’y a pas de file de bips en retard. Le volume se règle dans Windows. Un bouton haut-parleur se trouve immédiatement à gauche de chaque compteur `X/10` : clique pour couper ou réactiver uniquement ce bloc. Le haut-parleur barré indique un son coupé.

Les deux sons sont activés à l’ouverture complète de l’application. Le bouton change d’état après confirmation du service ; les deux boutons peuvent être brièvement indisponibles pendant cet échange ou la préparation du service. Les choix restent pendant Arrêter/Démarrer et Réessayer, jusqu’à la fermeture de l’application. Couper un son ne masque pas les joueurs et réactiver ne rejoue pas les arrivées passées. Couper Ely n’interrompt pas un son Asmo, et inversement. Aucune préférence n’est enregistrée sur disque.

**Une liste vide ne veut pas dire que la zone est vide.** Le compteur indique uniquement les lignes affichées. Un joueur silencieux n’est pas retiré sur un simple délai ; un décès ne vaut pas forcément disparition.

### Déplacer, arrêter et fermer

Fais glisser la barre du titre pour placer la fenêtre. Les boutons Réduire, Agrandir/Restaurer et Fermer restent disponibles. L’opacité s’applique aussi aux textes et aux icônes ; elle est fixe pour cette bêta. Les clics sur la fenêtre ne traversent pas vers le jeu.

**Arrêter** ferme la capture et vide la liste. Attends la fin de l’arrêt avant de changer d’interface réseau. Fermer la fenêtre arrête également le processus de capture local.

## Ce que le radar lit — et ce qu’il garde

La lecture se fait sur l’interface réseau sélectionnée, avec le filtre **`tcp port 13328`**. C’est un filtre de port, pas une identification exclusive du processus Aion 2. Le décodeur reconnaît ensuite les messages pris en charge pour construire la liste de contacts.

Dans cette version, le traitement reste **local** : les noms, factions et classes passent du processus Python à la fenêtre Flutter. Il n’y a pas de compte à créer, de télémétrie, de serveur de collecte ni d’envoi de ta liste à Eflash Solution. Les contacts restent en mémoire ; la capture en direct n’écrit pas de fichier PCAP ni d’historique de joueurs.

À l’ouverture, le moteur local démarre pour vérifier les dépendances et lister les interfaces. **La capture des paquets commence seulement après Démarrer.** Le radar ne lit pas la mémoire du jeu, ne modifie pas ses fichiers, n’injecte pas de paquets et ne joue aucune action à ta place. Les icônes sont déjà dans le paquet ; elles ne sont pas téléchargées pendant une session.

L’application ne recherche ni ne télécharge de mise à jour en arrière-plan. Tu télécharges le nouveau setup puis le lances : c’est lui qui met à niveau l’installation existante. Ouvrir le site Npcap depuis le setup passe par ton navigateur et reste une action séparée de la capture.

## Si quelque chose coince

| Ce que tu vois | À vérifier |
|---|---|
| **Aucune interface / Npcap indisponible** | Vérifie l’installation de Npcap, puis utilise Revérifier dans le setup ou relance le radar. |
| **Accès à la capture refusé** | Vérifie les autorisations Npcap. S’il a été installé avec un accès réservé aux administrateurs, le radar peut nécessiter un lancement avec ces droits. |
| **En attente / Synchronisation qui dure** | Vérifie que le jeu échange du trafic et que tu as choisi la bonne interface, notamment avec un VPN. Arrête la capture avant d’en sélectionner une autre. |
| **Capture active, mais aucun joueur** | Des apparitions peuvent avoir eu lieu avant le démarrage, ou ne pas être décodées. Ce statut ne garantit pas une liste complète. |
| **Moteur Python ou fichiers manquants** | Réinstalle le paquet complet. Copier seulement l’EXE ne suffit pas : ses bibliothèques, son backend et son Python doivent l’accompagner. |
| **Pas de son** | Vérifie d’abord le haut-parleur de la faction, puis le volume et la sortie Windows. Une actualisation d’un joueur déjà suivi reste normalement silencieuse. |
| **Fenêtre cachée par le jeu** | Le plein écran exclusif n’est pas validé. Essaie le mode fenêtré ou sans bordure. |

## Mise à jour et désinstallation

Pour mettre à jour, télécharge et lance le nouvel installateur : **pas besoin de désinstaller manuellement l’ancienne version**. Accepte la demande de droits Windows et garde le dossier proposé pour mettre à niveau cette installation. Le setup remplace les fichiers du radar et conserve son raccourci ainsi qu’une seule entrée dans les applications installées.

Ferme de préférence le radar avant de commencer. S’il est encore ouvert, le setup peut demander sa fermeture pour remplacer les fichiers : confirme cette étape. Vérifie le dossier de destination, surtout si tu as utilisé une version de test ailleurs que dans Program Files. Npcap et Visual C++ déjà compatibles restent en place.

Pour le retirer, passe par **Paramètres Windows → Applications → A2 pigeon radar → Désinstaller**. Le désinstalleur est prévu pour retirer les fichiers du radar, son Python privé et son raccourci. Il conserve **Npcap et Visual C++**, qui peuvent servir à d’autres logiciels, ainsi que tout Python installé séparément. Les journaux temporaires des installateurs ne sont pas un historique de capture et peuvent rester sur le PC.

## Où en est la bêta

La détection a été confirmée lors d’un essai en jeu dans les Abysses. Cela complète les tests et rejeux ci-dessous, sans mesurer la portée ni une avance sur la minimap.

La version **0.1.2** a passé **83 tests Flutter** et l’analyse sans problème. Son Python privé **3.13.17** a passé **75 tests backend, sans test ignoré**, puis le rejeu de **huit captures**, dont les cas Abysses. Les sept références précédentes gardent les mêmes contacts et sons ; le nouveau cas vérifie le camp reçu et le son associé.

La mise à niveau réelle **0.1.1 → 0.1.2** a réussi sur le poste de développement, sans désinstallation préalable : dossier et raccourci conservés, une seule entrée Windows en version 0.1.2 et **77 fichiers installés conformes** au paquet. Les **six fichiers partagés Npcap/Visual C++ contrôlés sont restés identiques**. La version installée a été relancée avec son Python privé.

Un PC vierge, l’installation réelle de prérequis absents et la désinstallation complète restent à tester. Les appels sonores des rejeux sont simulés : ils ne prouvent pas l’audibilité sur chaque PC.

Pour l’instant, pas de carte avec des points, pas de distance fiable, pas de CP/GS, ni de journal des potions ou compétences dans la fenêtre. La liste dépend des messages reçus et compris ; une mise à jour du jeu peut demander une adaptation. La compatibilité avec tous les serveurs et toutes les versions n’est pas établie. Le radar ne garantit ni de voir un adversaire avant la minimap, ni d’éviter un gank.

Si tu rencontres un souci, un retour simple aide déjà beaucoup : version utilisée, Windows, VPN ou non, statut affiché et ce que tu faisais à ce moment-là.

## Pour mettre les mains dedans

L’interface est en Flutter/Dart, la capture et le décodage en Python. Le package de développement s’appelle encore `a2_ef_radar` ; le programme distribué est `a2_pigeon_radar.exe`.

Pour travailler sur les sources : Flutter 3.29 / Dart 3.7, outils C++ Windows de Visual Studio, Python 3.12+ x64 et Npcap. Les dépendances Dart sont épinglées dans `pubspec.lock`.

```powershell
flutter pub get
flutter analyze
flutter test
python -B -X utf8 -m unittest discover -s backend/tests
flutter build windows --release
```

Les tests UI utilisent six états de liste anonymisés dans `test/fixtures`. Le test du Python privé demande `A2_RADAR_TEST_RUNTIME` pointant sur un dossier `runtime/python` installé ; le test backend de lecture PCAP demande `AION_TEST_PCAP`. Sans ces entrées, ces tests d’intégration sont ignorés. Les captures réseau et journaux bruts ne sont pas distribués.

Les scripts `tools/validate_capture_replay.py`, `tools/validate_sound_replay.py`, `tools/validate_sound_controls.py` et `tools/validate_installer.ps1` demandent des captures et rapports externes au format attendu. Le validateur des commandes audio écrit un nouveau rapport et refuse d’écraser un résultat existant ; il simule les appels sonores. Le validateur d’installateur reste lié au corpus de référence utilisé pour cette bêta. Le validateur audio demande explicitement `--abyss-reference` pour la référence du cas Abysses. Les tests UI seuls ne rejouent pas les paquets.

Pour fabriquer un setup, utiliser PowerShell 7 et `tools/build_installer.ps1` avec `-ISCCPath` vers le compilateur Inno épinglé, puis `-FlutterPath` si ton SDK est ailleurs que le chemin proposé. `-DownloadMissing` autorise le téléchargement des dépendances du [manifeste](installer/dependencies.lock.json) ; une empreinte différente est refusée. Le compilateur doit être préparé sur le poste de développement. Les sorties restent sous `build/installer`.

Merci aux projets et outils qui rendent ce genre d’expérimentation possible. Les illustrations de classes et de factions viennent de **NCSOFT** ; leurs sources sont conservées dans le [manifeste des icônes](assets/icons/manifest.json). Les composants tiers conservent leurs licences respectives. A2 pigeon radar est un projet indépendant, sans affiliation ni validation annoncée de NCSOFT.
