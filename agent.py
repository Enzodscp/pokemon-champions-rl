"""Joueur Showdown piloté par la politique entraînée (évaluation + jeu contre toi)."""

import numpy as np
import torch
from stable_baselines3 import PPO

from poke_env.environment import SinglesEnv
from poke_env.player import DefaultBattleOrder, Player

from features import embed_battle
from policy import MaskedActorCriticPolicy  # noqa: F401  (nécessaire pour PPO.load)


def load_policy(model_path: str):
    """Charge la politique d'un modèle sauvegardé par train.py."""
    model = PPO.load(model_path, device="cpu")
    return model.policy


class PolicyPlayer(Player):
    def __init__(self, policy, deterministic: bool = True, **kwargs):
        super().__init__(**kwargs)
        self.policy = policy
        self.deterministic = deterministic
        self.last_info = None

    def choose_move(self, battle):
        if getattr(battle, "wait", False):
            return DefaultBattleOrder()
        try:
            obs = embed_battle(battle)
            mask = np.array(SinglesEnv.get_action_mask(battle))
            with torch.no_grad():
                obs_dict = {
                    "observation": torch.as_tensor(
                        obs, device=self.policy.device
                    ).unsqueeze(0),
                    "action_mask": torch.as_tensor(
                        mask, device=self.policy.device
                    ).unsqueeze(0),
                }
                action, value, log_prob = self.policy.forward(
                    obs_dict, deterministic=self.deterministic
                )
            # certitude de l'IA et valeur estimée (utilisées par watch_battle.py)
            self.last_info = (float(value.reshape(-1)[0]), float(torch.exp(log_prob).reshape(-1)[0]))
            action = action.cpu().numpy()[0]
            return SinglesEnv.action_to_order(action, battle)
        except Exception as exc:  # ne jamais bloquer le combat
            print(f"[PolicyPlayer] erreur de décision ({exc!r}), coup aléatoire")
            return self.choose_random_move(battle)
