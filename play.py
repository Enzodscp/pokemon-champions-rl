"""Joue contre ton IA : le bot attend tes défis sur ton serveur Showdown local.

  1. Serveur lancé (node pokemon-showdown start --no-security), puis :  python play.py
  2. Ouvre http://localhost:8000, choisis un pseudo
  3. Défie "ChampBot" dans le format choisi (par défaut [Gen 9 Champions] Random Battle)

Format BSS avec tes équipes :
  python play.py --format gen9championsbssregmc --teams teams
Le bot joue une équipe tirée dans teams/ ; toi, tu construis la tienne dans le navigateur.
"""

import argparse
import asyncio
import sys

from poke_env import AccountConfiguration

import config
from agent import PolicyPlayer, load_policy
from teams import build_pool, format_needs_team


async def run(args):
    policy = load_policy(args.model)
    agent = PolicyPlayer(
        policy=policy,
        deterministic=not args.stochastic,
        account_configuration=AccountConfiguration(args.name, None),
        battle_format=args.format,
        max_concurrent_battles=1,
        team=build_pool(args.teams, args.my_team_weight),
    )
    print(f"{args.name} attend tes défis ({args.format}). Ctrl+C pour arrêter.")
    await agent.accept_challenges(None, args.n_battles)
    print(f"Terminé : {agent.n_won_battles} victoires du bot / {agent.n_finished_battles} combats")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=config.DEFAULT_MODEL_PATH)
    p.add_argument("--format", default=config.DEFAULT_FORMAT)
    p.add_argument("--teams", default=None, help="dossier d'équipes pour le bot")
    p.add_argument("--my-team-weight", type=int, default=1)
    p.add_argument("--name", default="ChampBot")
    p.add_argument("--n-battles", type=int, default=1000,
                   help="nombre de défis à accepter avant de s'arrêter")
    p.add_argument("--stochastic", action="store_true",
                   help="le bot tire ses actions au hasard selon sa politique (moins prévisible)")
    args = p.parse_args()
    if format_needs_team(args.format) and not args.teams:
        sys.exit(f"Le format {args.format} demande des équipes : ajoute --teams teams")
    if args.teams and not format_needs_team(args.format):
        args.teams = None
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
