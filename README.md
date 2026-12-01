# Pokémon Champions RL

IA qui apprend à jouer aux combats **Pokémon Champions** par **apprentissage par renforcement** (PPO),
en s'entraînant sur un serveur **Pokémon Showdown** lancé en local.

Projet personnel — Enzo Colombet, BTS SIO option SLAM (IPSSI Marne-la-Vallée).

## Pourquoi ce projet

Le jeu Pokémon Champions est fermé : impossible de l'accélérer ou de l'automatiser pour entraîner une IA.
Pokémon Showdown, le simulateur open source de la communauté, possède un mod `champions` avec les mêmes
règles et données. En le lançant en local, sans interface, on peut enchaîner des milliers de combats très vite.

L'objectif : obtenir un adversaire capable de jouer avec et contre mes propres équipes, pour m'entraîner.

## Fonctionnement

```
 PPO (Stable-Baselines3 / PyTorch)
        │  action (attaque, switch, méga-évolution ; actions illégales masquées)
        │  observation (118 valeurs) + récompense
        ▼
 ChampionsEnv (poke-env)  ──WebSocket──▶  serveur Showdown local (mod champions)
```

- **Observation** (`features.py`) : chaque tour est converti en un vecteur de 118 nombres — mes 4 attaques
  (puissance, efficacité, STAB, précision, priorité…), les 6 Pokémon de l'équipe, PV, types, boosts, statuts,
  météo, hazards, talents adverses révélés…
- **Actions** : attaquer, changer de Pokémon, méga-évoluer. Les actions illégales sont masquées (`policy.py`).
- **Récompense** (`config.py`, `shaping.py`) : PV et KO infligés ou subis, statuts, gros bonus de victoire, plus
  un *reward shaping* « à potentiel » (non farmable) qui valorise les boosts, hazards, écrans et bons changements
  de Pokémon, et punit les coups inutiles (Protect raté, attaque sur un immunisé…).
- **Entraînement** : d'abord contre des bots (aléatoire, puissance max, heuristique), puis en *self-play*.

## Résultats et démarche

- Entraînement en Random Battle puis au format **BSS** (3 contre 3) avec mes propres équipes et une dizaine
  d'équipes méta, sur plusieurs millions de pas.
- Une dizaine de versions successives (v1 → v9), principalement sur la récompense : à chaque version,
  j'observe les combats avec `watch_battle.py` (journal tour par tour des choix de l'IA et de sa certitude),
  je repère un comportement absurde, puis j'ajuste la récompense ou l'observation.
- Le détail des versions est dans [`NOTES_DEV.md`](NOTES_DEV.md).

## Limites connues

- Au team preview, les 3 Pokémon emmenés sont choisis au hasard (l'IA ne décide que pendant le combat).
- L'IA ne voit pas encore les objets.
- Les doubles (VGC) ne sont pas gérés : l'espace d'actions est beaucoup plus grand.

## Installation

Prérequis : Python 3.10+, Node.js 18+, git.

```bash
python -m venv .venv
.venv\Scripts\activate            # Linux/macOS : source .venv/bin/activate
pip install -r requirements.txt
```

## Utilisation

```bash
# 1. Serveur Showdown local (terminal dédié)
bash start_server.sh               # Windows : serveur.bat

# 2. Vérification rapide
python smoke_test.py

# 3. Entraînement (contre un bot, puis en self-play)
python train.py --mode bots --opponent heuristic --timesteps 500000 --num-envs 4
python train.py --mode selfplay --resume models/ppo_champions --timesteps 2000000

# 4. Format BSS avec des équipes (exports Showdown dans teams/)
python train.py --format gen9championsbssregmc --teams teams --my-team-weight 3

# 5. Évaluer, observer, jouer contre l'IA
python evaluate.py --model models/ppo_champions --n-battles 100
python watch_battle.py --n-battles 5 --opponent heuristic
python play.py                     # puis http://localhost:8000, défier ChampBot
```

Sous Windows, `lancer.bat` regroupe ces commandes dans un menu.

## Fichiers principaux

| Fichier | Rôle |
|---|---|
| `config.py` | formats, valeurs de récompense, chemins |
| `features.py` | état du combat → vecteur de 118 valeurs |
| `abilities.py` | talents qui annulent des attaques |
| `shaping.py` | bonus et malus de récompense |
| `policy.py` | politique PPO avec masque d'actions |
| `envs.py` | environnements contre bot et en self-play |
| `train.py` / `evaluate.py` | entraînement / taux de victoire |
| `watch_battle.py` / `decision_log.py` | journal des décisions |
| `agent.py` / `play.py` | l'IA joue / accepte tes défis |
| `teams/` | équipes au format export Showdown |

## Technologies

Python · PyTorch · Stable-Baselines3 (PPO) · Gymnasium · poke-env · Pokémon Showdown (Node.js)
