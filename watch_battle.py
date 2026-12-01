"""Fait jouer l'IA et écrit, pour chaque combat, un log lisible de ses décisions.

  python watch_battle.py                          # 5 combats contre le bot heuristique
  python watch_battle.py --opponent maxpower --n-battles 10
  python watch_battle.py --format gen9championsbssregmc --teams teams

Un fichier par combat dans logs/, plus un résumé statistique à la fin.
Rien n'est modifié dans le modèle : c'est uniquement de l'observation.
"""

import argparse
import asyncio
import sys
from pathlib import Path

import config
from agent import PolicyPlayer, load_policy
from decision_log import DecisionStats, format_turn
from envs import OPPONENTS
from teams import build_pool, format_needs_team


class LoggingPlayer(PolicyPlayer):
    def __init__(self, *args, log_dir="logs", **kwargs):
        super().__init__(*args, **kwargs)
        self.log_dir = Path(log_dir)
        self.log_dir.mkdir(parents=True, exist_ok=True)
        self.stats = DecisionStats()

    def choose_move(self, battle):
        order = super().choose_move(battle)
        if getattr(battle, "wait", False) or battle.active_pokemon is None:
            return order
        try:
            text, kind, name = format_turn(battle, order, self.last_info)
            self.stats.add(kind, name)
            with open(self.log_dir / f"{battle.battle_tag}.txt", "a", encoding="utf-8") as f:
                f.write(text + "\n\n")
        except Exception as exc:  # le log ne doit jamais casser un combat
            print(f"[log] erreur ignorée : {exc!r}")
        return order


async def run(args):
    policy = load_policy(args.model)
    team = build_pool(args.teams, args.my_team_weight)
    agent = LoggingPlayer(
        policy=policy, battle_format=args.format, max_concurrent_battles=1,
        team=team, log_dir=args.out, deterministic=not args.stochastic,
    )
    opponent = OPPONENTS[args.opponent](
        battle_format=args.format, max_concurrent_battles=1, team=team)
    await agent.battle_against(opponent, n_battles=args.n_battles)

    print(f"\nRésultats contre {args.opponent} :")
    for tag, battle in agent.battles.items():
        outcome = "VICTOIRE" if battle.won else "défaite"
        print(f"  {tag} : {outcome} en {battle.turn} tours")
        with open(Path(args.out) / f"{tag}.txt", "a", encoding="utf-8") as f:
            f.write(f"=== {outcome} en {battle.turn} tours ===\n")
    print("\n" + agent.stats.summary())
    print(f"\nLogs détaillés dans le dossier {args.out}/")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default=config.DEFAULT_MODEL_PATH)
    p.add_argument("--format", default=config.DEFAULT_FORMAT)
    p.add_argument("--teams", default=None)
    p.add_argument("--my-team-weight", type=int, default=1)
    p.add_argument("--opponent", choices=list(OPPONENTS), default="heuristic")
    p.add_argument("--n-battles", type=int, default=5)
    p.add_argument("--out", default="logs")
    p.add_argument("--stochastic", action="store_true")
    args = p.parse_args()
    if format_needs_team(args.format) and not args.teams:
        sys.exit(f"Le format {args.format} demande des équipes : ajoute --teams teams")
    if args.teams and not format_needs_team(args.format):
        args.teams = None
    asyncio.run(run(args))


if __name__ == "__main__":
    main()
