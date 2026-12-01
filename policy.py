"""Politique PPO avec masque d'actions légales.

Le serveur indique à chaque tour quelles actions sont possibles (attaques,
changements, méga-évolution...). Le masque force les logits des actions
illégales à -inf pour que l'IA ne puisse jamais les choisir.
Même structure que l'exemple officiel de poke-env.
"""

import torch
from stable_baselines3.common.policies import ActorCriticPolicy
from stable_baselines3.common.torch_layers import BaseFeaturesExtractor

from config import N_FEATURES


class FeaturesExtractor(BaseFeaturesExtractor):
    """Récupère le vecteur d'observation dans l'obs dict {observation, action_mask}."""

    def __init__(self, observation_space):
        super().__init__(observation_space, features_dim=N_FEATURES)

    def forward(self, obs):
        return obs["observation"]


class MaskedActorCriticPolicy(ActorCriticPolicy):
    def __init__(self, *args, **kwargs):
        super().__init__(
            *args,
            **kwargs,
            net_arch=[256, 256],
            features_extractor_class=FeaturesExtractor,
        )

    def forward(self, obs, deterministic=False):
        self._mask = obs["action_mask"]
        return super().forward(obs, deterministic)

    def evaluate_actions(self, obs, actions):
        self._mask = obs["action_mask"]
        return super().evaluate_actions(obs, actions)

    def _get_action_dist_from_latent(self, latent_pi):
        action_logits = self.action_net(latent_pi)
        mask = torch.zeros_like(action_logits).masked_fill(
            self._mask == 0, float("-inf")
        )
        return self.action_dist.proba_distribution(action_logits + mask)
