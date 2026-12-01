"""À lancer EN PREMIER, serveur Showdown démarré.

Vérifie que poke-env sait jouer le format sur ton serveur et que
l'environnement RL fonctionne, avant de lancer un entraînement long.

  python smoke_test.py
  python smoke_test.py --format gen9championsbssregmc --teams teams
"""

import argparse
import asyncio
import sys

import numpy as np

import config
from envs import make_bot_env
from teams import build_pool, format_needs_team


async def bots_only(fmt: str, n: int, teams_dir):
    from poke_env.player import RandomPlayer, SimpleHeuristicsPlayer

    team = build_pool(teams_dir)
    a = SimpleHeuristicsPlayer(battle_format=fmt, max_concurrent_battles=5, team=team)
    b = RandomPlayer(battle_format=fmt, max_concurrent_battles=5, team=team)
    await a.battle_against(b, n_battles=n)
    print(f"[1/2] bots : heuristic {a.n_won_battles}/{n} victoires vs random "
          f"(attendu : nettement > 50 %)")


def env_check(fmt: str, teams_dir):
    env = make_bot_env(fmt, "random", teams_dir)
    obs, _ = env.reset()
    rng = np.random.default_rng(0)
    steps, total_reward, done = 0, 0.0, False
    while not done:
        mask = np.asarray(obs["action_mask"])
        action = np.int64(rng.choice(np.flatnonzero(mask)))
        obs, reward, terminated, truncated, _ = env.step(action)
        total_reward += reward
        steps += 1
        done = terminated or truncated
    env.close()
    assert np.asarray(obs["observation"]).shape == (config.N_FEATURES,), (
        f"observation {np.asarray(obs['observation']).shape} != ({config.N_FEATURES},) : "
        "config.N_FEATURES doit correspondre à features.py"
    )
    print(f"[2/2] env  : combat terminé en {steps} pas, récompense cumulée "
          f"{total_reward:.1f}, observation de taille {np.asarray(obs['observation']).shape}")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--format", default=config.DEFAULT_FORMAT)
    p.add_argument("--teams", default=None, help="dossier d'équipes (formats non aléatoires)")
    p.add_argument("--n-battles", type=int, default=10)
    args = p.parse_args()
    if format_needs_team(args.format) and not args.teams:
        sys.exit(f"Le format {args.format} demande des équipes : ajoute --teams teams")
    if args.teams and not format_needs_team(args.format):
        args.teams = None
    if args.teams:
        pool = build_pool(args.teams)
        print(f"Équipes chargées : {', '.join(pool.names)}")
    asyncio.run(bots_only(args.format, args.n_battles, args.teams))
    env_check(args.format, args.teams)
    print("OK : tu peux lancer train.py")


if __name__ == "__main__":
    main()
