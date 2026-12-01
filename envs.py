"""Environnements d'entraînement (API Gymnasium / PettingZoo via poke-env)."""

import numpy as np
from gymnasium.spaces import Box
from stable_baselines3.common.monitor import Monitor

from poke_env.battle import AbstractBattle
from poke_env.environment import SinglesEnv
from poke_env.player import MaxBasePowerPlayer, RandomPlayer, SimpleHeuristicsPlayer

try:
    from poke_env.environment import SingleAgentWrapper
except ImportError:  # selon la version de poke-env
    from poke_env.environment.single_agent_wrapper import SingleAgentWrapper

import config
from features import embed_battle
from shaping import ShapingTracker
from teams import build_pool

OPPONENTS = {
    "random": RandomPlayer,
    "maxpower": MaxBasePowerPlayer,
    "heuristic": SimpleHeuristicsPlayer,
}


class ChampionsEnv(SinglesEnv):
    """Combat singles Champions : observation = N_FEATURES nombres, 26 actions possibles
    (6 switchs + 4 attaques x [normal, méga, z, dynamax, téra], masquées si illégales)."""

    def __init__(self, **kwargs):
        super().__init__(**kwargs)
        self.observation_spaces = {
            agent: Box(-1, 4, shape=(config.N_FEATURES,), dtype=np.float32)
            for agent in self.possible_agents
        }
        self._shaping = ShapingTracker()

    def calc_reward(self, battle: AbstractBattle) -> float:
        base = self.reward_computing_helper(
            battle,
            fainted_value=config.FAINTED_VALUE,
            hp_value=config.HP_VALUE,
            status_value=config.STATUS_VALUE,
            victory_value=config.VICTORY_VALUE,
        )
        # + bonus pour boosts, hazards et écrans (id(battle) : chaque agent a son propre objet)
        return base + self._shaping.bonus(id(battle), battle)

    def embed_battle(self, battle: AbstractBattle):
        return embed_battle(battle)


def _env(battle_format, teams_dir, my_team_weight):
    # Le choix des Pokémon au team preview est aléatoire en singles (poke-env),
    # on le précise pour éviter l'avertissement.
    return ChampionsEnv(
        battle_format=battle_format,
        log_level=40,
        open_timeout=None,
        team=build_pool(teams_dir, my_team_weight),
        choose_on_teampreview=False,
    )


def make_bot_env(battle_format: str, opponent: str = "heuristic",
                 teams_dir=None, my_team_weight: int = 1) -> Monitor:
    """Un environnement où l'IA affronte un bot scripté. Fonction de module
    (et non lambda) pour rester utilisable avec SubprocVecEnv."""
    env = _env(battle_format, teams_dir, my_team_weight)
    opp = OPPONENTS[opponent](start_listening=False)
    return Monitor(SingleAgentWrapper(env, opp))


def make_selfplay_env(battle_format: str, teams_dir=None, my_team_weight: int = 1):
    """Un environnement à deux agents : les deux côtés utilisent la même politique."""
    return _env(battle_format, teams_dir, my_team_weight)
