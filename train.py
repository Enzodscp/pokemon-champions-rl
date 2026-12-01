"""Entraînement PPO.

Deux modes :
  bots      l'IA affronte un bot scripté (random / maxpower / heuristic).
            Idéal pour démarrer : le signal d'apprentissage est stable.
  selfplay  les deux côtés jouent avec la même politique.
            À lancer ensuite (--resume) pour dépasser le niveau des bots.

Exemples :
  python train.py --mode bots --opponent heuristic --timesteps 500000
  python train.py --mode selfplay --resume models/ppo_champions --timesteps 2000000
  python train.py --format gen9championsbssregmc --teams teams --timesteps 500000
"""

import argparse
import os
import sys
from functools import partial

from stable_baselines3 import PPO
from stable_baselines3.common.callbacks import CheckpointCallback
from stable_baselines3.common.vec_env import SubprocVecEnv

import config
from envs import OPPONENTS, make_bot_env, make_selfplay_env
from policy import MaskedActorCriticPolicy
from teams import format_needs_team


def build_bot_vec_env(battle_format, opponent, num_envs, teams_dir, weight):
    factory = partial(make_bot_env, battle_format, opponent, teams_dir, weight)
    return SubprocVecEnv([factory for _ in range(num_envs)]), num_envs


def build_selfplay_vec_env(battle_format, num_envs, teams_dir, weight):
    import supersuit as ss

    env = make_selfplay_env(battle_format, teams_dir, weight)
    vec_env = ss.pettingzoo_env_to_vec_env_v1(env)
    vec_env = ss.concat_vec_envs_v1(
        vec_env,
        num_vec_envs=num_envs,
        num_cpus=num_envs,
        base_class="stable_baselines3",
    )
    # chaque env contient 2 agents -> 2 sous-environnements
    return vec_env, 2 * num_envs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--mode", choices=["bots", "selfplay"], default="bots")
    p.add_argument("--opponent", choices=list(OPPONENTS), default="heuristic")
    p.add_argument("--format", default=config.DEFAULT_FORMAT)
    p.add_argument("--teams", default=None,
                   help="dossier d'équipes (.txt, export Showdown) pour les formats non aléatoires")
    p.add_argument("--my-team-weight", type=int, default=1,
                   help="combien de fois plus souvent tirer teams/my_team.txt (ex: 3)")
    p.add_argument("--timesteps", type=int, default=200_000)
    p.add_argument("--num-envs", type=int, default=4,
                   help="processus de combat en parallèle (adapte à ton CPU)")
    p.add_argument("--rollout-size", type=int, default=3072,
                   help="nombre total de pas collectés avant chaque mise à jour")
    p.add_argument("--lr", type=float, default=3e-4)
    p.add_argument("--save", default=config.DEFAULT_MODEL_PATH)
    p.add_argument("--resume", default=None,
                   help="chemin d'un modèle existant à poursuivre")
    p.add_argument("--checkpoint-every", type=int, default=100_000)
    args = p.parse_args()

    if format_needs_team(args.format) and not args.teams:
        sys.exit(f"Le format {args.format} demande des équipes : ajoute --teams teams")
    if args.teams and not format_needs_team(args.format):
        print("Format aléatoire : --teams est ignoré.")
        args.teams = None

    os.makedirs(os.path.dirname(args.save) or ".", exist_ok=True)

    if args.mode == "bots":
        vec_env, n_sub_envs = build_bot_vec_env(
            args.format, args.opponent, args.num_envs, args.teams, args.my_team_weight)
    else:
        vec_env, n_sub_envs = build_selfplay_vec_env(
            args.format, args.num_envs, args.teams, args.my_team_weight)

    n_steps = max(args.rollout_size // n_sub_envs, 64)
    batch_size = min(128, n_steps * n_sub_envs)

    if args.resume:
        print(f"Reprise depuis {args.resume}")
        model = PPO.load(args.resume, env=vec_env, device="cpu", custom_objects={
            "observation_space": vec_env.observation_space,
            "action_space": vec_env.action_space})
    else:
        model = PPO(
            MaskedActorCriticPolicy,
            vec_env,
            learning_rate=args.lr,
            n_steps=n_steps,
            batch_size=batch_size,
            gamma=config.GAMMA,
            ent_coef=0.01,
            device="cpu",
            verbose=1,
        )

    checkpoint = CheckpointCallback(
        save_freq=max(args.checkpoint_every // n_sub_envs, 1),
        save_path=os.path.dirname(args.save) or ".",
        name_prefix=os.path.basename(args.save) + "_ckpt",
    )

    try:
        model.learn(total_timesteps=args.timesteps, callback=checkpoint,
                    reset_num_timesteps=args.resume is None)
    except KeyboardInterrupt:
        print("Interrompu : sauvegarde du modèle en cours...")
    finally:
        model.save(args.save)
        vec_env.close()
        print(f"Modèle sauvegardé dans {args.save}.zip")


if __name__ == "__main__":
    main()
