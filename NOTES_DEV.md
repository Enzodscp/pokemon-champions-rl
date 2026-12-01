# Notes de développement

Une IA (PPO, PyTorch) qui s'entraîne sur **Pokémon Showdown en local**, avec le mod
`champions` (mêmes règles et données que Pokémon Champions), puis contre laquelle tu peux
jouer pour t'entraîner.


## Comment ça marche

Le vrai jeu Pokémon Champions est fermé : on ne peut ni l'accélérer ni l'automatiser.
Pokémon Showdown a en revanche un mod `champions` dans son dépôt officiel, donc on s'entraîne
sur un simulateur headless qui enchaîne les combats très vite.

```
 PPO (stable-baselines3 / PyTorch)
        │  actions (26, masquées si illégales)  /  observation (111 nombres) + récompense
        ▼
 ChampionsEnv (envs.py, poke-env)  ──WebSocket──▶  serveur Showdown local (mod champions)
```

- **Observation** (`features.py`, v2) : tes 4 attaques (puissance, efficacité, STAB, catégorie, précision, priorité), les 6 Pokémon de ton équipe (PV, types vs l'adversaire, meilleure attaque, vitesse), PV des actifs et
  KO de chaque côté, boosts, stats de base, statuts, capacités adverses révélées, hazards, météo, méga-évolution.
- **Actions** : attaquer, changer de Pokémon, méga-évoluer. Les actions illégales sont masquées (`policy.py`).
- **Récompense** (`config.py`) : PV et KO infligés/subis, statuts, gros bonus de victoire.
- **Algorithme** : PPO, d'abord contre des bots (`--mode bots`), puis en self-play (`--mode selfplay`).

## Installation

Prérequis : Python 3.10+, Node.js 18+, git.

```bash
python -m venv .venv && source .venv/bin/activate     # Windows : .venv\Scripts\activate
pip install -r requirements.txt
# PyTorch : si besoin, suis la commande de https://pytorch.org (version CPU suffisante)
```

## Utilisation

**1. Lance le serveur Showdown local** (terminal dédié, à laisser ouvert) :

```bash
bash start_server.sh        # clone smogon/pokemon-showdown, npm install, démarre sur :8000
```

**2. Vérifie que tout marche** (quelques secondes) :

```bash
python smoke_test.py
```

Si le format n'est pas reconnu, mets à jour le serveur (`git pull` dans `pokemon-showdown/`) :
les formats Champions changent à chaque régulation.

**3. Entraîne l'IA** :

```bash
# Étape A : contre un bot scripté (apprentissage stable)
python train.py --mode bots --opponent heuristic --timesteps 500000 --num-envs 4

# Étape B : self-play, en repartant du modèle précédent
python train.py --mode selfplay --resume models/ppo_champions --timesteps 2000000
```

Interrompre avec Ctrl+C sauvegarde le modèle. Des checkpoints sont écrits dans `models/`.

**4. Mesure le niveau** :

```bash
python evaluate.py --model models/ppo_champions --n-battles 100
```

**5. Joue contre elle** : `python play.py`, ouvre `http://localhost:8000`, choisis un pseudo
et défie `ChampBot` en `[Gen 9 Champions] Random Battle`.

## À quoi s'attendre

- ~100 000 pas : l'IA bat le bot aléatoire, joue des coups sensés, ne sait pas encore switcher intelligemment.
- Quelques millions de pas (plusieurs heures sur CPU, davantage de `--num-envs` = plus vite) : elle
  devrait battre les bots scriptés de façon régulière. Le self-play fait ensuite monter le niveau.
- Le goulot d'étranglement est le serveur Showdown (CPU), pas le réseau de neurones.

## Limites actuelles et suite

Ce projet entraîne sur le format **singles à équipes aléatoires** (`gen9championsrandombattle`).
C'est le plus simple à faire marcher, et la politique y apprend les bases transférables
(types, calculs de dégâts, KO, switchs). Mais ce n'est pas encore l'entraînement au jeu
« cartouche » que tu pratiques :

1. **BSS (`gen9championsbssregmc`)** : il faut fournir des équipes (la tienne + un pool d'équipes
   méta, exports Showdown) et gérer le choix des 3 Pokémon au team preview.
2. **VGC / doubles (`gen9championsvgc2026regmc`)** : poke-env fournit `DoublesEnv`, mais l'espace
   d'actions et les observations sont bien plus grands. Le benchmark VGC-Bench (arXiv 2506.10326)
   est un bon point de départ.
3. **Un adversaire plus proche de la ladder** : les stats d'usage Smogon (celles qu'utilise PokeDD)
   peuvent servir à générer des équipes réalistes et à enrichir l'observation.

Autres pistes : un réseau plus riche (embeddings d'espèces, de capacités), une ligue de self-play
(on garde d'anciens checkpoints comme adversaires), et PokéChamp (`sethkarten/pokechamp`),
un agent minimax + LLM qui sert de très bon adversaire de comparaison.

## Fichiers

| Fichier | Rôle |
|---|---|
| `start_server.sh` | installe et lance Showdown en local |
| `smoke_test.py` | vérifie format + environnement |
| `config.py` | formats, récompenses, chemins |
| `features.py` | état du combat → vecteur de 111 nombres |
| `policy.py` | politique PPO avec masque d'actions |
| `envs.py` | environnements contre bot et en self-play |
| `train.py` | entraînement |
| `evaluate.py` | taux de victoire contre les bots |
| `agent.py` / `play.py` | l'IA joue / accepte tes défis |

## Entraîner avec des équipes (BSS)

Les formats « cartouche » (BSS, VGC) ne génèrent pas d'équipes : il faut en fournir.

1. Mets des équipes (export Showdown) dans `teams/` : `my_team.txt` est la tienne, ajoute 5 à 10
   équipes méta variées (voir `teams/LISEZMOI.txt`). Valide chacune dans le teambuilder de ton
   serveur local avant de t'en servir.
2. Teste : `python smoke_test.py --format gen9championsbssregmc --teams teams`
3. Entraîne : `python train.py --format gen9championsbssregmc --teams teams --my-team-weight 3 --timesteps 300000`
   (mêmes paliers qu'avant : `--opponent random`, puis `maxpower`, puis `heuristic`, avec `--resume`)
4. Évalue : `python evaluate.py --format gen9championsbssregmc --teams teams`
5. Joue : `python play.py --format gen9championsbssregmc --teams teams`

Limites connues : en singles, poke-env choisit **au hasard** les 3 Pokémon emmenés au team preview
(l'IA ne choisit que les actions du combat) ; l'IA ne voit pas encore les objets ni les talents.
Un modèle entraîné en Random Battle peut servir de point de départ avec `--resume`.

## Comprendre ce que fait l'IA (log de décisions)

```bash
python watch_battle.py --n-battles 5 --opponent heuristic
```

Écrit un fichier par combat dans `logs/` (tour par tour : PV, statuts, boosts, attaques et switchs
disponibles, choix de l'IA, sa certitude et l'avantage qu'elle s'estime) et affiche un résumé :
part d'attaques, de capacités de statut et de switchs, capacités les plus utilisées.

## Récompense : boosts, hazards et écrans (shaping.py)

En plus des PV, des KO et des statuts, l'IA reçoit un bonus quand elle améliore sa situation
par un boost de stats (Iron Defense, Swords Dance...), des hazards (Toxic Spikes, Stealth Rock)
ou des écrans (Reflect, Light Screen, Tailwind), et un malus quand elle les perd ou quand
l'adversaire en profite. Les valeurs se règlent dans `config.py` (`SHAPING_*`).
Forme « à potentiel » : les bonus ne s'accumulent pas, donc impossible de farmer des points
en se boostant sans fin, et gagner reste l'objectif final. `SHAPING_SCALE = 0` désactive tout.

Attention : `ep_rew_mean` n'est plus comparable aux anciens entraînements. Juge les progrès
avec `evaluate.py` et `watch_battle.py` (part de capacités de statut dans le résumé).

## Bonus d'événements (v5)

En plus du potentiel, `shaping.py` lit le journal du combat et ajoute des bonus ponctuels :
flinch infligé (Mimi-Tout / Fake Out), dégâts réduits par un de nos écrans, méga-évolution
(une fois par combat), et un petit malus quand une attaque adverse nous rate (pour que
gagner « par chance » compte moins). Les boosts s'empilent de façon convexe
(`SHAPING_STACK_FACTOR`). Réglages dans `config.py`. `python check_shaping.py` vérifie la détection.

## Récompenses v6 (échelle x4, victoire = 100)

Tout est dans `config.py`, exprimé en « barres de PV » x `HP_VALUE`. Nouveautés : contrecoup remboursé à 70 %
(Flare Blitz), bonus pour les coups super efficaces / malus résisté et immunisé, écrans peu payés à la pose mais
bien payés quand ils bloquent un coup de la bonne catégorie. `check_shaping.py` affiche aussi ces événements.
Sauvegarde `models\ppo_bss.zip` avant de reprendre : l'échelle de récompense a changé.

## v8 : Protect, Relais, soins

- Protect qui échoue (plusieurs fois d'affilée) : gros malus ; Protect réussi mais inutile (l'adversaire n'agit pas sur nous) : malus ; Protect qui bloque : petit bonus.
- Relais avec boosts : bonus proportionnel à la valeur des boosts passés (convexe : le cumul compte), 2 par combat maximum.
- Soins par attaque : +15 % du soin en plus des PV récupérés.
- Nouvelle observation (112 entrées) : Protect utilisé au tour précédent. Ancien modèle : `python migrate_model.py models/ppo_bss.zip models/ppo_bss_v8.zip`.

## v9 : talents, échecs, STAB, changements de stats, affinité de types

- **Observation (118 entrées)** : mon dernier coup a échoué, l'adversaire s'est protégé, talent adverse qui annule chacune de mes
  4 attaques (talent connu, sinon proportion des talents possibles). L'efficacité des attaques en tient compte (`abilities.py`).
- **Échecs punis plus fort** : coup qui échoue (Pics Toxik en trop, Coup Bas inutile...) x2 si répété ; Protect raté/inutile ;
  attaque dans un Protect ; attaque sur un immunisé.
- **Bonus** : STAB qui touche, coup qui change les stats (Danse Lames, Vent Glace), Fake Out tenté, flinch (x2,7).
  Boosts de stats x1,5 ; la vitesse compte plus quand on est plus lent que l'adversaire (Vent Glace).
- **Affinité de types** dans le potentiel : bien changer de Pokémon est récompensé, mal changer coûte (non farmable).
- Migration d'un ancien modèle : `python migrate_model.py models/ppo_bss.zip models/ppo_bss_v9.zip`.
