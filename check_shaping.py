"""Vérifie que les bonus d'événements (flinch, ratés, méga, écrans) sont bien détectés
dans TON installation de poke-env. Joue au hasard quelques combats et compte les événements.

  python check_shaping.py --format gen9championsbssregmc --teams teams --n-battles 10
"""
import argparse

import numpy as np

import config
from envs import make_bot_env


def find_tracker(env):
    while env is not None:
        if hasattr(env, "_shaping"):
            return env._shaping
        env = getattr(env, "env", None)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--format", default=config.DEFAULT_FORMAT)
    p.add_argument("--teams", default=None)
    p.add_argument("--n-battles", type=int, default=10)
    p.add_argument("--opponent", default="random", choices=["random", "maxpower", "heuristic"],
                   help="random utilise Protect : indispensable pour tester le signal « adversaire protégé »")
    a = p.parse_args()
    env = make_bot_env(a.format, a.opponent, a.teams, 1)
    tracker = find_tracker(env)
    done_battles, obs = 0, env.reset()[0]
    flags = np.zeros(7)  # Protect série, dernier coup raté, Protect adverse, 4 immunités de talent
    rng = np.random.default_rng(0)
    total = 0.0
    while done_battles < a.n_battles:
        legal = np.flatnonzero(obs["action_mask"])
        obs, r, term, trunc, _ = env.step(np.int64(rng.choice(legal)))
        total += r
        flags += (np.asarray(obs["observation"])[-7:] > 0)
        if term or trunc:
            done_battles += 1
            obs = env.reset()[0]
    print("Événements détectés sur", a.n_battles, "combats :", tracker.stats)
    names = ["série Protect", "mon coup raté", "adversaire protégé", "immunité talent 1",
             "immunité talent 2", "immunité talent 3", "immunité talent 4"]
    print("Entrées d'observation actives (nombre de tours) :",
          {n: int(v) for n, v in zip(names, flags)})
    print("Note : les compteurs mélangent les deux côtés (l'adversaire aussi est suivi), ce qui est sans effet sur l'entraînement.")
    print("(0 partout = poke-env ne fournit pas le journal : préviens-moi)")
    env.close()


if __name__ == "__main__":
    main()
