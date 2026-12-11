# How to : générer des placeholders VO de A à Z

Ce guide suit une génération complète, de l'installation jusqu'au rendu dans REAPER. Les captures utilisent des données de démonstration (personnages `Testchar` et `Otherchar`, lecteur `V:`).

**Sommaire**

1. [Installer](#1-installer)
2. [Préparer la clé ElevenLabs](#2-préparer-la-clé-elevenlabs)
3. [Préparer le tableur](#3-préparer-le-tableur)
4. [Lancer le logiciel](#4-lancer-le-logiciel)
5. [Remplir les réglages](#5-remplir-les-réglages)
6. [Charger l'onglet et vérifier les personnages](#6-charger-longlet-et-vérifier-les-personnages)
7. [Donner une voix à chaque personnage](#7-donner-une-voix-à-chaque-personnage)
8. [Générer](#8-générer)
9. [Ouvrir le projet dans REAPER et rendre](#9-ouvrir-le-projet-dans-reaper-et-rendre)
10. [Relancer plus tard](#10-relancer-plus-tard)
11. [Dépannage](#11-dépannage)

---

## 1. Installer

1. Installe **Python 3.13** depuis [python.org](https://www.python.org/downloads/). Pendant l'installation, coche **« Add python.exe to PATH »**.
2. Récupère le projet :

```powershell
git clone https://github.com/Merolun/VO_Creator.git
```

Sa seule dépendance (`openpyxl`, qui sert à lire les `.xlsx`) s'installe toute seule au premier lancement par double-clic (étape 4). Pour l'installer à la main : `pip install -r requirements.txt`.

## 2. Préparer la clé ElevenLabs

1. Sur [elevenlabs.io](https://elevenlabs.io), connecte-toi, puis ouvre **Profile → API Keys** et crée une clé.
2. Pour ne pas avoir à la ressaisir, enregistre-la **une fois** comme variable d'environnement Windows, puis ouvre un **nouveau** terminal :

```powershell
setx ELEVENLABS_API_KEY "ta_cle_ici"
```

Tu peux aussi la coller à chaque session dans le champ **Clé API** de la fenêtre. Elle n'est jamais écrite sur le disque.

Le bouton **Tester la clé**, à côté du champ, vérifie la clé auprès d'ElevenLabs sans consommer de crédit et affiche les caractères restants sur ton forfait.

> ⚠️ Colle **uniquement** la clé, sans espace ni retour à la ligne. Une clé qui en contient est refusée avec un message explicite.

**Forfait :** le logiciel demande du WAV 48 kHz. Si ton forfait ElevenLabs ne l'autorise pas, il passe automatiquement en 24 kHz et le signale dans le journal. REAPER rééchantillonne au rendu.

## 3. Préparer le tableur

Le logiciel lit **un onglet à la fois**. Il cherche la ligne d'en-têtes qui contient `SOUND FILE REFERENCE`, donc les lignes d'explication placées au-dessus ne posent aucun problème.

| Colonne (en-tête) | Obligatoire | Rôle |
|---|---|---|
| `SOUND FILE REFERENCE` | ✅ | Nom du fichier final, sans extension. |
| `GROUP` | ✅ | Section du projet REAPER (`Dialog`, `Combat`…). |
| `LITERAL UTTERANCE` | ✅ (la colonne) | Texte à dire. La cellule peut être vide (voir les onomatopées). |
| `REVISED` | — | Prioritaire sur tout le reste s'il est rempli. |
| `SUGGESTED UTTERANCE(S)` | — | Utilisé si `REVISED` est vide. S'il y a plusieurs propositions, une par ligne, la première est prise. |
| `VARIATIONS` | — | Nombre de variations quand le nom **n'a pas** de suffixe numéroté. |
| `MOOD / DIRECTION`, `MOOD` ou `DIRECTION` | — | Direction de jeu, envoyée comme audio tag `[...]`. |
| `MOOD INTENSITY` | — | Intensité de 1 à 5, ou de 1 à 10 (au choix dans la fenêtre). |
| `SUBGROUP #1` | — | Sert à nommer le personnage quand le nom ne suit pas le schéma `Vo_<Rôle>_<Personnage>_…`. |

Les en-têtes sont reconnus sans tenir compte de la casse ni des espaces en trop. Les colonnes peuvent être dans n'importe quel ordre.

**Règles appliquées :**

- **Lignes prises en compte** : seules les lignes dont le nom commence par `Vo_` (majuscules ou minuscules) sont des fichiers. Les titres de section du tableur sont ignorés, tout comme la colonne `STATUS`.
- **Variations** :
  - un nom déjà numéroté (`…_01`) est pris tel quel ;
  - un nom sans numéro avec `VARIATIONS = 3` donne `…_01`, `…_02` et `…_03`.
- **Texte envoyé** : `[<intensité> <mood>] <texte>`. Par exemple, `Mood = angry`, `Intensity = 5` et `No!` donnent `[extremely angry] No!`.
- **Intensité** : sur l'échelle 1-5, les mots utilisés sont `slightly`, `mildly`, `moderately`, `very` et `extremely`. Sur l'échelle 1-10, les mêmes mots couvrent chacun deux valeurs : 1-2, 3-4, etc.
- **Lignes sans texte** (efforts, coups, morts…) : une onomatopée est choisie à partir des mots-clés du nom (voir l'[étape 5](#5-remplir-les-réglages)). Ces lignes sont listées « à vérifier » dans le rapport.

## 4. Lancer le logiciel

**Double-clique sur `Lancer VO Creator.bat`**, à la racine du projet. Au premier lancement, il installe la dépendance (une fenêtre noire s'affiche quelques secondes), puis ouvre le logiciel. Tu peux créer un raccourci de ce fichier sur le Bureau (clic droit → Envoyer vers → Bureau).

Depuis un terminal, la commande équivalente est `python -m vo_creator`.

![Fenêtre au premier lancement](images/01_fenetre_vide.png)

> 💡 **Premier essai sans risque** : lance `$env:VO_CREATOR_FAKE_CLIENT = "1"; python -m vo_creator`. Tout fonctionne de la même façon, mais le faux client génère du silence au lieu d'appeler ElevenLabs. Aucun crédit n'est consommé.

## 5. Remplir les réglages

Utilise les boutons **Parcourir**. Ces réglages sont mémorisés pour la prochaine fois.

| Champ | Quoi mettre | Exemple |
|---|---|---|
| **Tableur (.xlsx)** | Le tableur VO. La liste des onglets se remplit toute seule. | `V:\VO_Demo.xlsx` |
| **Racine des assets** | Le dossier **au-dessus** des dossiers de personnages, dans les Originals Wwise. Le logiciel y cherche un sous-dossier qui porte le nom de chaque personnage, à n'importe quelle profondeur. | `V:\Originals\Voices\English(US)` |
| **Gabarit (.rpp)** | Ton projet REAPER de référence. Ses réglages, sa chaîne FX du master et son format de rendu sont conservés ; ses pistes sont remplacées. | `V:\Gabarit_Demo.rpp` |
| **Dossier de sortie** | Où ranger les générations, **en dehors** de Wwise. | `V:\Sorties` |
| **Onglet** | L'onglet à traiter. Il se charge **automatiquement** dès qu'il est choisi. Le bouton **Recharger** relit le tableur après une modification. | `Testchar` |
| **Échelle d'intensité** | `1-5` ou `1-10`, selon l'échelle utilisée dans la colonne `MOOD INTENSITY`. | `1-5` |
| **Clé API** | Pré-remplie si `ELEVENLABS_API_KEY` existe. **Tester la clé** affiche `✅ Clé valide : … caractères restants` ou la raison du refus. | — |
| **Onomatopées (avancé)** | Repliées par défaut : clique sur le bouton pour les afficher. Le texte envoyé pour les lignes sans texte (format ci-dessous). Les valeurs par défaut conviennent dans la plupart des cas. | — |

![Clé testée et onomatopées dépliées](images/04b_cle_et_onomatopees.png)

**Format des onomatopées** : une règle par ligne, sous la forme `mots-clés = son | son | …`.

```
Attack = Hah! | Hyah! | Hrah!
Effort = Hngh! | Hup!
Hit, Hurt = Ugh! | Agh!
Death = Aaargh…
Dazed, Confused = Uhhh…?
Poisoned = Khh… khh…
Sleep = Zzz…
* = Hmph.
```

- Les mots-clés sont cherchés comme mots entiers du nom de fichier, sans tenir compte de la casse : `…_Light_Attack_03` contient `Attack`.
- Les sons alternent selon le numéro de variation : `_01` donne « Hah! », `_02` « Hyah! », `_03` « Hrah! », `_04` à nouveau « Hah! »…
- La **première** règle qui correspond l'emporte.
- La ligne `* = …` est **obligatoire** : c'est le son par défaut. La zone de texte défile, donc fais-la descendre pour voir les dernières lignes.

## 6. Charger l'onglet et vérifier les personnages

Dès que tu choisis un onglet, la liste des personnages se remplit. Si tu changes ensuite la racine des assets avec **Parcourir**, les dossiers sont re-détectés automatiquement.

![Onglet chargé : personnages détectés](images/02_onglet_charge.png)

| Colonne | Signification |
|---|---|
| ☑ / ☐ | Clique sur la case pour inclure ou exclure le personnage. |
| **Personnage** | Déduit du nom `Vo_<Rôle>_<Personnage>_…`, ou à défaut de `GROUP` + `SUBGROUP #1`. |
| **Fichiers** | Nombre de fichiers attendus, variations comprises. |
| **Statut** | `✅ Prêt` : rien ne bloque. `⚠ Voix manquante` : assigne une voix (étape 7). `⚠ Dossier à choisir` : utilise **Dossier…**. `— Exclu` : personnage décoché. |
| **Dossier** | Le dossier Originals trouvé. `(aucun)` : rien trouvé, tout sera généré, avec un message dans le journal. `(à choisir)` : plusieurs dossiers correspondent. |
| **Voix** | La voix ElevenLabs assignée. |

**Boutons :**

- **Renommer / fusionner** : corrige un nom mal déduit. Pour fusionner, sélectionne plusieurs lignes (Ctrl+clic) et donne-leur le même nom.
- **Dossier…** : choisis le bon dossier quand la colonne affiche `(à choisir)`. La génération est refusée tant que ce n'est pas fait.
- **Voix…**, ou **double-clic** sur la ligne : voir l'étape suivante.

## 7. Donner une voix à chaque personnage

**Double-clique** sur un personnage, ou sélectionne-le puis clique sur **Voix…**.

![Voice Design : 3 propositions](images/03_voice_design.png)

Deux possibilités :

- **Tu as déjà une voix ElevenLabs** : colle son `voice_id`, puis clique sur **Utiliser ce voice_id**.
- **Tu veux en créer une** :
  1. Décris-la **en anglais**, de façon concrète : âge, timbre, accent, attitude, débit. Par exemple : *« Male dwarf warrior, deep gravelly voice, warm but gruff, middle-aged, slow delivery »*.
  2. Clique sur **Proposer 3 voix**, puis écoute chaque proposition avec **Écouter**.
  3. Clique sur **Choisir** sous celle qui te convient. La voix est créée sur ton compte ElevenLabs et retenue pour ce personnage lors des prochaines sessions.

![Voix assignées](images/04_voix_assignees.png)

Le statut passe à `✅ Prêt`. Un personnage coché **sans voix** bloque la génération.

## 8. Générer

1. Laisse **Forcer la régénération** décoché, sauf si tu veux vraiment refaire des fichiers qui existent déjà.
2. Clique sur **Planifier et générer**. Une fenêtre d'**aperçu** liste chaque fichier avec le **texte exact** qui sera envoyé à ElevenLabs. Rien n'est envoyé tant que tu n'as pas cliqué sur **Générer**.

   ![Aperçu avant génération](images/05_apercu.png)

   - Le nombre de caractères en haut correspond aux **crédits ElevenLabs** qui seront consommés.
   - Les lignes **surlignées en jaune** sont des onomatopées choisies automatiquement pour des lignes sans texte. Vérifie qu'elles conviennent ; sinon, clique sur **Annuler**, ajuste la table d'onomatopées et relance.
3. Clique sur **Générer**. La barre de progression et le journal suivent la génération :

   ![Génération terminée](images/06_generation_terminee.png)

   Le bouton **Annuler**, à côté de « Planifier et générer », arrête la génération après le fichier en cours. Les fichiers déjà générés sont conservés et leur projet REAPER est écrit. Une relance plus tard ne génère que ce qui manque.

4. Le **rapport** s'ouvre à la fin :

   ![Rapport de fin](images/07_rapport.png)

   - **Ouvrir dans REAPER** ouvre directement le projet du personnage. Il faut que les fichiers `.rpp` soient associés à REAPER dans Windows, ce qui est le cas par défaut après son installation.
   - **Ouvrir le dossier** ouvre le dossier du projet dans l'Explorateur.

**Gestion des erreurs :**

- **Coupure réseau** : 3 nouvelles tentatives, puis le fichier est classé en échec et la génération continue.
- **Clé refusée ou quota épuisé** : la génération s'arrête. Les projets sont quand même écrits avec les fichiers déjà générés.

**Ce qui est créé** (un projet par personnage) :

```
V:\Sorties\
├── Otherchar\
│   └── Otherchar_2026-12-10_1847\
│       ├── Otherchar_2026-12-10_1847.rpp
│       └── Audio\VO_Enemy_Otherchar_Dialog_Taunt_01.wav
└── Testchar\
    └── Testchar_2026-12-10_1847\
        ├── Testchar_2026-12-10_1847.rpp
        └── Audio\
            ├── Vo_Ally_Testchar_Combat_Attack_01.wav
            ├── …
            └── Vo_Ally_Testchar_Reactions_Hurt_01.wav
```

## 9. Ouvrir le projet dans REAPER et rendre

Ouvre le `.rpp` généré, depuis le bouton **Ouvrir dans REAPER** du rapport ou par double-clic dans l'Explorateur. Tu y trouves :

- **Ton gabarit** : réglages, chaîne FX du master, format de rendu.
- **Pistes de section** : `****DIALOG*****`, `****COMBAT*****`…, une par valeur de `GROUP`, dans l'ordre du tableur.
- **Une piste par préfixe** de fichier, par exemple `Vo_Ally_Testchar_Dialog_Greeting_`.
- **Les items en escalier**, dans l'ordre du tableur, chacun 2 s après la fin du précédent, toutes pistes confondues. Tu peux écouter le projet d'une traite.
- **Une région par item**, nommée avec le nom de fichier complet.

**Pour le rendu :**

1. Édite les prises si besoin (coupes, fondus, niveaux).
2. Ouvre **File → Render**. Le motif de nom de fichier est déjà `$region`, et le dossier de rendu est celui du personnage sous la racine des assets.
3. Choisis **Bounds : All project regions**, puis lance le rendu. Chaque région produit un fichier qui porte exactement son nom de référence.

> Si aucun dossier de personnage n'a été trouvé, le dossier de rendu reste celui de ton gabarit : vérifie-le avant de rendre.

## 10. Relancer plus tard

- Tes réglages et les voix de tes personnages sont mémorisés.
- Un nouveau lancement **ne régénère pas** :
  - les fichiers déjà présents dans le dossier Originals du personnage ;
  - les fichiers déjà générés lors d'un lancement précédent, même s'ils ne sont pas encore rendus.
- Quand tout existe déjà, le logiciel l'indique et n'envoie rien.
- Chaque lancement crée son propre dossier `<Personnage>_<date_heure>`, donc rien n'est écrasé.

## 11. Dépannage

| Symptôme | Cause probable | Solution |
|---|---|---|
| « Clé API refusée… espaces ou retours à la ligne » | Du texte en trop a été collé dans le champ Clé API. | Vide le champ (Ctrl+A, Suppr) et recolle uniquement la clé. |
| Le double-clic sur `Lancer VO Creator.bat` n'ouvre rien | Python absent du PATH, ou erreur au démarrage (masquée sans console). | Ouvre un terminal dans le dossier et lance `python -m vo_creator` pour voir le message. |
| « Clé API refusée par ElevenLabs » | La clé est invalide ou a été révoquée. | Crée une nouvelle clé sur elevenlabs.io. |
| Arrêt pour quota | Plus de crédits. | Recharge ton compte, puis relance : ce qui a déjà été généré ne sera pas refait. |
| `(aucun)` dans la colonne Dossier | Mauvaise racine, ou nom de dossier différent du nom du personnage. | Corrige la racine, ou renomme le personnage pour qu'il corresponde au dossier. |
| « Racine des assets non renseignée » dans le journal | L'onglet a été chargé avant que la racine soit choisie. | Choisis la racine avec **Parcourir** : les dossiers sont re-détectés automatiquement. |
| « Ouvrir dans REAPER » ouvre un autre logiciel | Les `.rpp` ne sont pas associés à REAPER. | Clic droit sur un `.rpp` → Ouvrir avec → REAPER → « Toujours ». |
| `(à choisir)` dans la colonne Dossier | Plusieurs dossiers portent le nom du personnage. | Sélectionne la ligne, puis **Dossier…**. |
| « Il manque la ligne par défaut » | La ligne `* = …` des onomatopées a été effacée. | Ajoute par exemple `* = Hmph.` |
| En-tête introuvable / colonne manquante | L'onglet n'a pas de ligne contenant `SOUND FILE REFERENCE`, `GROUP` et `LITERAL UTTERANCE`. | Vérifie l'orthographe des en-têtes de l'onglet. |
| Rien n'est généré | Tous les fichiers existent déjà. | Normal. Coche **Forcer la régénération** pour refaire des fichiers. |
