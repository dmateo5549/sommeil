# Graphique du sommeil

Ce projet trace un graphique des nuits (temps au lit, temps de sommeil et efficacité du sommeil) à partir d'un fichier Excel (`.xlsx`) exporté de l'application de suivi du sommeil.

Le résultat est une page HTML5 autonome, `graphique_sommeil.html`. Le graphique est construit en HTML et CSS (pas d'image), et la page s'ouvre directement dans un navigateur, sans connexion à Internet.

## Sommaire

- [Structure du projet](#structure-du-projet)
- [Prérequis](#prérequis)
- [Installation de l'environnement virtuel Python](#installation-de-lenvironnement-virtuel-python)
- [Format du fichier de données](#format-du-fichier-de-données)
- [Utilisation](#utilisation)
- [Lecture du graphique](#lecture-du-graphique)
- [Calculs effectués](#calculs-effectués)
- [Dépannage](#dépannage)

## Structure du projet

| Fichier / dossier | Rôle |
|---|---|
| `main.py` | Script principal : lit le fichier Excel, calcule les indicateurs et trace le graphique |
| `data2.xlsx` | Fichier de données utilisé par défaut |
| `graphique_sommeil.html` | Page HTML5 générée par `main.py` : graphique de toutes les nuits, chaque ligne se déplie pour afficher le rapport de la nuit |
| `resume_nocturne.py` | Génère le rapport d'une nuit (indicateurs, courbes, tableaux) et le fragment réutilisé par le graphique |
| `resume_nocturne.html` | Rapport autonome d'une nuit, généré par `resume_nocturne.py` |
| `datas/` | Exports CSV bruts de l'appareil de mesure (non utilisés par `main.py`) |
| `AGENTS.md` | Consignes de travail pour les assistants de code |

## Prérequis

- **[uv](https://docs.astral.sh/uv/)** : gestionnaire de paquets et d'environnements Python.
- **Python 3** : uv l'utilise pour créer l'environnement. Le projet a été testé avec Python 3.14.
- Un terminal (Bash, Zsh, Fish, PowerShell ou invite de commandes).
- Les bibliothèques Python suivantes, installées dans l'environnement :
  - `pandas` : lecture et manipulation du fichier Excel ;
  - `openpyxl` : lecture des fichiers `.xlsx` par pandas ;
  - `ephem` : calcul astronomique des dates de pleine lune.

## Installation de l'environnement virtuel Python

L'environnement virtuel est créé **en dehors du projet**, dans `$HOME/work/envs/sommeil`. Il n'apparaît donc pas dans le dépôt. Toutes les commandes ci-dessous sont à lancer depuis le dossier du projet, sauf indication contraire.

### 1. Se placer dans le dossier du projet

```bash
cd /chemin/vers/sommeil
```

### 2. Vérifier que uv est installé

```bash
uv --version
```

Si la commande n'est pas trouvée, installez uv en suivant la [documentation officielle](https://docs.astral.sh/uv/getting-started/installation/).

### 3. Créer l'environnement virtuel

```bash
uv venv "$HOME/work/envs/sommeil" --python 3.14
```

Cette commande crée le dossier `$HOME/work/envs/sommeil/`, avec son propre interpréteur Python.

> Pour utiliser la dernière version de Python disponible sur votre machine, remplacez `--python 3.14` par `--python 3` ou retirez l'option.

### 4. Installer les bibliothèques du projet

```bash
uv pip install --python "$HOME/work/envs/sommeil/bin/python" pandas openpyxl ephem
```

Sous Windows (PowerShell), le chemin de l'interpréteur est `$HOME\work\envs\sommeil\Scripts\python.exe` :

```powershell
uv pip install --python "$HOME\work\envs\sommeil\Scripts\python.exe" pandas openpyxl ephem
```

### 5. Vérifier l'installation

```bash
"$HOME/work/envs/sommeil/bin/python" -c "import pandas, openpyxl, ephem; print('pandas', pandas.__version__); print('openpyxl', openpyxl.__version__); print('ephem', ephem.__version__)"
```

Si les trois versions s'affichent sans erreur, l'environnement est prêt.

### 6. Activer l'environnement virtuel

Pour utiliser `python` directement dans le terminal, activez l'environnement. Selon votre shell :

| Shell / système | Commande |
|---|---|
| Bash ou Zsh (Linux, macOS) | `source "$HOME/work/envs/sommeil/bin/activate"` |
| Fish | `source "$HOME/work/envs/sommeil/bin/activate.fish"` |
| PowerShell (Windows) | `& "$HOME\work\envs\sommeil\Scripts\Activate.ps1"` |
| Invite de commandes (Windows) | `"%USERPROFILE%\work\envs\sommeil\Scripts\activate.bat"` |

Une fois activé, le nom `(sommeil)` apparaît au début de la ligne de commande. Les commandes `python` et `pip` utilisent alors cet environnement.

> **Remarque PowerShell :** si l'activation est refusée avec une erreur de politique d'exécution, lancez une fois :
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 7. Quitter l'environnement virtuel

Lorsque vous avez terminé :

```bash
deactivate
```

### Bonnes pratiques

- L'environnement est situé hors du projet : rien à ignorer dans Git pour lui.
- Activez l'environnement (étape 6) à chaque nouvelle session de terminal, ou utilisez le chemin complet de l'interpréteur comme à l'étape 5.
- Pour ajouter une bibliothèque plus tard, lancez `uv pip install --python "$HOME/work/envs/sommeil/bin/python" <paquet>`.

## Format du fichier de données

Le script lit par défaut le fichier `data2.xlsx`, feuille par défaut de pandas (la première). Il recherche les colonnes par mots-clés, sans tenir compte de la casse. Les colonnes suivantes sont utilisées :

| Mots-clés recherchés | Colonne attendue (exemple) | Contenu |
|---|---|---|
| `jour` | `Jour` | Date du réveil (ex. `2026-11-09` pour la nuit du 8 au 9 novembre). Le script en déduit la date du soir, qui identifie la nuit |
| `couch` | `Couché à` | Heure du coucher (ex. `23h`, `22h30`) |
| `endorm` | `Endormissement` | Délai d'endormissement (ex. `5min`) |
| `heure` + `veil` | `Heure Réveils Nocturnes` | Heure du premier réveil nocturne (ex. `4h`) |
| `dur` + `veil` | `Durée Réveils nocturnes` | Durée des réveils nocturnes (ex. `2h`) |
| `lever` | `Lever à` | Heure du lever (ex. `7h30`) |
| `sport` | `Sport la veille` | Activité de la veille ; la mention « nage » active le repère de natation |
| `caf` | `Café la veille` | Heure du café de la veille ; une valeur présente active le repère café |
| `qualit` | `Qualité de la nuit (1 à 5)` | Qualité ressentie de la nuit, note de 1 à 5 |
| `forme` | `Forme au réveil (1 à 5)` | Forme ressentie au réveil, note de 1 à 5 |

Les colonnes `Durée Sommeil`, `Score`, `IAH` et les autres indicateurs sont présentes dans l'export mais ne sont pas utilisées par le script.

### Formats d'heure acceptés

Le script comprend plusieurs écritures :

| Écriture | Signification |
|---|---|
| `23h` | 23 h 00 |
| `22h30` ou `22h 30` | 22 h 30 |
| `7h` | 7 h 00 |
| `5min` | 5 minutes |
| `1,5` ou `1.5` | 1,5 heure (1 h 30) |
| Valeur horaire Excel | Heure au format date/heure natif d'Excel |

Une ligne est ignorée si l'heure de coucher, l'heure de lever ou la date est absente ou illisible.

## Utilisation

Avec l'environnement activé, depuis le dossier du projet.

Avec le fichier par défaut (`data2.xlsx`) :

```bash
python main.py
```

Avec un autre fichier :

```bash
python main.py chemin/vers/mon_fichier.xlsx
```

Sans activer l'environnement, utilisez directement son interpréteur :

```bash
"$HOME/work/envs/sommeil/bin/python" main.py
```

Le script :

1. lit le fichier Excel et calcule les indicateurs de chaque nuit ;
2. affiche dans le terminal une ligne par nuit (jour, durée de sommeil, efficacité) ;
3. enregistre la page dans `graphique_sommeil.html`, dans le dossier courant.

Exemple de sortie :

```
dim 15/11 → lun 16/11 2026-11-15  sommeil=5h25  eff=74.7 %
lun 16/11 → mar 17/11 2026-11-16  sommeil=6h55  eff=98.8 %
...
Page HTML enregistrée : graphique_sommeil.html
```

## Lecture du graphique

Chaque ligne horizontale correspond à une nuit. L'axe horizontal représente l'heure, de 21 h à 9 h du matin.

Chaque ligne est nommée par le soir et le matin de la nuit, par exemple `jeu 03/12 → ven 04/12`.

Cliquer sur une ligne de nuit affiche le rapport de cette nuit (voir [Rapport de nuit](#rapport-de-nuit)).

Les repères sont rangés dans une colonne entre la date et le graphique, avec 7 emplacements fixes. Les 4 premiers sont utilisés (pleine lune, week-end, natation, café), les 3 suivants sont réservés pour de futurs repères. Pour en ajouter un, il suffit de compléter la liste `REPERES` dans `main.py`.

- **Barre bleu foncé (Eveil)** : temps passé au lit, du coucher au lever.
- **Barre bleue (Sommeil)** : temps de sommeil effectif. Une interruption apparaît lorsque la nuit comporte des réveils nocturnes.
- **Carré gris clair (Week-End)** : nuit du vendredi au samedi ou du samedi au dimanche.
- **Carré cyan (Natation la veille)** : une séance de natation a été faite la veille.
- **Carré rouge (1 Café la veille)** : un café a été bu la veille.
- **Rond jaune (Pleine lune)** : la nuit est une nuit de pleine lune (voir [Calculs effectués](#calculs-effectués)).
- **Colonnes de droite** : chaque colonne porte un titre (Dormi, Cumul, Efficacité, Qualité, Forme).
- **Dormi et Efficacité** : durée de sommeil (ex. `7h05`) et efficacité du sommeil en pourcentage. L'efficacité s'affiche en rouge lorsqu'elle est inférieure à 85 %.
- **Cumul (rose)** : cumul hebdomadaire, affiché sur la ligne `dim → lun`. C'est la somme des durées de sommeil des nuits commençant du lundi soir au dimanche soir. Il n'apparaît que pour les semaines complètes (7 nuits).
- **Jauges Qualité et Forme** : à droite de l'efficacité, la qualité ressentie de la nuit et la forme au réveil, en 5 points. Les points sont rouges pour une note de 1 ou 2, neutres pour 3, verts pour 4 ou 5. Une nuit sans note n'a pas de jauge ; survoler une jauge affiche la note.
- **Phrase en haut à droite** : pourcentage des nuits dont l'efficacité est inférieure à 85 %.

### Rapport de nuit

Cliquer sur une ligne de nuit déplie le rapport correspondant juste en dessous ; un nouveau clic le replie. Les courbes se dessinent à l'ouverture.

Le rapport contient :
- **Cartes** : durée de sommeil (calcul de `main.py`), SpO₂ moyenne et minimale, pouls moyen, IAH résiduel.
- **Courbes** : SpO₂ (seuils de 90 % et 88 %) et fréquence cardiaque, de 22h à 6h30.
- **Données Saturation (Checkme)** : SpO₂ moyenne, médiane et minimale, puis la répartition du temps en trois intervalles (95 % – 100 %, 90 % – 94 %, < 90 %), avec durée et pourcentage.
- **Données BPM (Checkme)** : moyenne, médiane, intervalle (min – max), écart-type, répartition du temps (< 50 bpm, 50 – 69 bpm, ≥ 70 bpm), et nombre de pics (pouls supérieur à la médiane de 15 bpm pendant au moins 10 s).
- **Données PPC (OSCAR)** : durée d'utilisation, pression P95, apnées obstructives, hypopnées, IAH résiduel.

Les durées supérieures à une heure s'affichent en heures et minutes (ex. `6 h 16 min`).

Sources :
- **Samsung** (`data2.xlsx`) : durée de sommeil et temps au lit, via `main.py`.
- **Checkme** (`datas/Checkme*.csv`) : SpO₂ et pouls, une mesure toutes les 2 secondes. Seules les nuits du 18 au 20 novembre 2026 ont ces données.
- **OSCAR** (`oscar.db`, dans `~/Documents/OSCAR20_Data`) : sessions PPC, pression et événements respiratoires.
- **ResMed** (fichiers `*_BRP.edf` du même dossier) : débit brut, utilisé pour mesurer la durée des hypopnées.

Une hypopnée est reconnue lorsque le débit baisse d'au moins 30 % par rapport à sa valeur habituelle pendant au moins 10 s, dans une fenêtre de ±40 s autour de l'événement OSCAR. Sans cette baisse, elle est indiquée comme « non confirmée ». Lorsqu'aucun fichier de débit ne couvre l'événement, elle est indiquée « débit non disponible ».

Une nuit sans données Checkme n'affiche ni courbes ni tableaux SpO₂ et BPM ; une nuit sans données OSCAR n'affiche pas de tableau PPC. Aucun message ne les remplace.

Utilisation :

```bash
"$HOME/work/envs/sommeil/bin/python" resume_nocturne.py 2026-11-19
```

Le rapport est enregistré dans `resume_nocturne.html`. Sans date, la nuit du 19 novembre 2026 est générée.

Les chemins OSCAR et ResMed sont définis en tête de `resume_nocturne.py` (`DOSSIER_OSCAR`, `DOSSIER_RESMED`) ; ils correspondent à l'ordinateur où les données sont stockées.

## Calculs effectués

Pour chaque nuit, avec toutes les durées exprimées en heures :

| Indicateur | Formule |
|---|---|
| Temps au lit | `lever - coucher` (modulo 24 h, pour gérer le passage à minuit) |
| Sommeil | `temps au lit - endormissement - réveils nocturnes` |
| Efficacité du sommeil | `100 × sommeil / temps au lit` |

Les nuits dont le temps au lit est nul ne donnent pas d'efficacité (valeur 0 %).

### Pleine lune

Une nuit est marquée d'un rond jaune lorsque la pleine lune survient entre **midi le jour de la nuit** et **midi le lendemain**. Les dates de pleine lune sont calculées avec la bibliothèque `ephem`, en heure locale de la machine.

## Dépannage

| Symptôme | Cause probable et solution |
|---|---|
| `ModuleNotFoundError: No module named 'pandas'` (ou `openpyxl`, `ephem`) | Le script est lancé avec un autre Python que celui de l'environnement. Activez `sommeil` (étape 6) ou lancez le script avec `"$HOME/work/envs/sommeil/bin/python"`. Si les paquets manquent, refaites l'étape 4. |
| `uv: command not found` | uv n'est pas installé ou n'est pas dans le `PATH`. Voir l'étape 2. |
| `Using Python ... environment` avec un mauvais interpréteur | Relancez l'étape 3 avec `--python` pointant vers la version voulue. |
| `colonne introuvable: (...)` | Le fichier Excel ne contient pas une colonne attendue. Vérifiez les en-têtes (voir [Format du fichier de données](#format-du-fichier-de-données)). |
| `Aucune nuit exploitable trouvée dans le fichier.` | Aucune ligne n'a de coucher, de lever et de date lisibles. Vérifiez le format des heures. |
| `FileNotFoundError` | Le chemin du fichier Excel est incorrect. Lancez le script depuis le dossier du projet ou indiquez le chemin complet. |
