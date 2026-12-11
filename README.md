# VO Creator

Générateur de **voice-over placeholder** : à partir d'un tableur VO (`.xlsx`), VO Creator génère avec ElevenLabs les fichiers audio qui manquent encore, les nomme selon la convention du tableur et les dépose dans un **projet REAPER prêt à éditer et à rendre**.

![Fenêtre principale après une génération](docs/images/06_generation_terminee.png)

## Ce que fait le logiciel

1. **Lit un onglet du tableur** : nom de fichier (`SOUND FILE REFERENCE`), texte, variations, mood, intensité. Il en déduit les personnages.
2. **Écarte ce qui existe déjà** : les fichiers présents dans le dossier Originals du personnage et ceux des générations précédentes.
3. **Montre un aperçu de chaque texte envoyé**, avec le coût en caractères, puis **génère le reste avec ElevenLabs** (`eleven_v3`). Le mood et l'intensité sont transmis sous forme d'*audio tags*, avec une voix par personnage créée par Voice Design.
4. **Écrit un projet REAPER par personnage** avec une piste par préfixe, des pistes de section, un item et une région par fichier, et un rendu `$region` vers le dossier du personnage. Le rapport de fin ouvre directement chaque projet dans REAPER.

## Démarrage rapide

Prérequis : **Windows**, **Python 3.13**, un compte **ElevenLabs** (clé API) et **REAPER**.

```powershell
git clone https://github.com/Merolun/VO_Creator.git
```

Puis **double-clique sur `Lancer VO Creator.bat`** : il installe la dépendance au premier lancement et ouvre le logiciel. En terminal : `pip install -r requirements.txt` puis `python -m vo_creator`.

Le bouton **Tester la clé** vérifie ta clé ElevenLabs et affiche les crédits restants, sans en consommer.

Pour découvrir l'interface **sans consommer de crédits** (le faux client génère du silence) :

```powershell
$env:VO_CREATOR_FAKE_CLIENT = "1"; python -m vo_creator
```

👉 **Le guide pas à pas, de l'installation au rendu REAPER : [docs/HOW_TO.md](docs/HOW_TO.md)**

## Ce qui est produit

```
<Dossier de sortie>\
└── <Personnage>\
    └── <Personnage>_<AAAA-MM-JJ_HHMM>\       ← un dossier par lancement, jamais écrasé
        ├── <Personnage>_<AAAA-MM-JJ_HHMM>.rpp
        └── Audio\
            ├── Vo_Ally_<Personnage>_Dialog_Anger_01.wav
            └── …
```

## Confidentialité

- La clé API n'est **jamais enregistrée**. Elle est lue depuis `ELEVENLABS_API_KEY` ou saisie dans la fenêtre.
- Les réglages sont stockés dans `%APPDATA%\VO_Creator\config.json`, hors du dépôt.
- Le dossier `Source Exemple/`, qui contient des données de projet réelles, n'est jamais versionné.

## Développement

| Action | Commande |
|---|---|
| Lancer les tests | `python -W error -m unittest` |
| Lancer le logiciel | `python -m vo_creator` |

La carte des modules et les conventions sont dans [CLAUDE.md](CLAUDE.md).
