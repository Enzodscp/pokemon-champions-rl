"""Mesure le taux de victoire du modèle contre les bots de référence.

  python evaluate.py --model models/ppo_champions --n-battles 100
  python evaluate.py --format gen9championsbssregmc --teams teams --n-battles 100
"""

import argparse
import asyncio
import sys

import config
from agent import PolicyPlayer, load_policy
from envs import OPPONENTS
from teams import build_pool, format_needs_team


async def run(args):
    policy = load_policy(args.model)
    team = build_pool(args.teams, args.my_team_weight)
    print(f"Format : {args.format}\n--- Taux de victoire du modèle ---")
    for name, cls in OPPONENTS.items():
        agent = PolicyPlayer(
            policy=policy, battle_format=args.format, max_concurrent_battles=10, team=team
        )
        opponent = cls(battle_format=args.format, max_concurrent_battles=10, team=team)
        await agent.battle_against(opponent, n_battles=args.n_battles)
        wr = 100 * agent.n_won_battles / max(agent.n_finished_battles, 1)
        print(f"vs {name:<10} {wr:5.1f} %  ({agent.n_won_battles}/{agent.n_finished_battles})")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=config.DEFAULT_MODEL_PATH)
    p.add_argument("--format", default=config.DEFAULT_FORMAT)
    p.add_argument("--teams", default=None, help="dossier d'équipes (formats non aléatoires)")
    p.add_argument("--my-team-weight", type=int, default=1)
    p.add_argument("--n-battles", type=int, default=100)
    args = p.parse_args()
    if format_needs_team(args.format) and not args.teams:
        sys.exit(f"Le format {args.format} demande des équipes : ajoute --teams teams")
    if args.teams and not format_needs_team(args.format):
        args.teams = None
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
