"""Transforme l'état d'un combat poke-env en vecteur de N_FEATURES nombres (v2).

Le même vecteur est utilisé à l'entraînement (envs.py) et quand l'IA joue
pour de vrai (agent.py). Il est toujours calculé du point de vue du joueur
qui décide, ce qui permet le self-play avec une seule politique.

Contenu (118 valeurs) :
  28  mes 4 attaques x 7 (puissance, efficacité, STAB, physique, spéciale, précision, priorité)
  10  stats de base de mon actif et de l'actif adverse (atk, def, spa, spd, spe)
  10  boosts de stats des deux actifs
   4  PV des actifs, KO de chaque côté
  42  mes 6 emplacements d'équipe x 7 (dans l'ordre des actions de switch !)
   2  menace des attaques adverses déjà révélées, nombre de capacités révélées
   2  statuts des deux actifs
   8  hazards (roche, pics, pics toxiques, toile) de chaque côté
   4  météo (soleil, pluie, sable, neige)
   1  méga-évolution disponible
   1  Protect utilisé au tour précédent (0, 0.5 ou 1 selon le nombre de tours d'affilée) : un 2e
      Protect de suite a peu de chances de marcher
   1  mon dernier coup a échoué (« But it failed »)
   1  l'adversaire s'est protégé à son dernier tour
   4  talent adverse qui annule chacune de mes 4 attaques (0 à 1 ; connu ou parmi les possibles)
Le multiplicateur d'efficacité des attaques tient compte de ces talents (ex. Séisme vs Lévitation = x0).
"""

import numpy as np

from poke_env.battle import AbstractBattle
from poke_env.data import GenData

from abilities import immunity_fraction

BOOST_STATS = ("atk", "def", "spa", "spd", "spe")
BASE_STATS = ("atk", "def", "spa", "spd", "spe")
N_SLOT_FEATURES = 7


# ----------------------------------------------------------------------------
# Petits utilitaires (tous tolérants : jamais d'exception si une info manque)
# ----------------------------------------------------------------------------
def _attr(obj, name, default=None):
    """getattr tolérant : certaines données de mod (Champions) n'ont pas toutes les clés
    (KeyError au lieu d'AttributeError), on renvoie alors la valeur par défaut."""
    try:
        v = getattr(obj, name)
    except Exception:
        return default
    return default if v is None else v


def _mult(atk_type, defender, chart) -> float:
    """Efficacité d'un type d'attaque contre un Pokémon (1.0 si inconnu)."""
    if atk_type is None or defender is None or defender.type_1 is None:
        return 1.0
    return float(
        atk_type.damage_multiplier(defender.type_1, defender.type_2, type_chart=chart)
    )


def _best_type_mult(attacker, defender, chart) -> float:
    """Meilleure efficacité parmi les types de `attacker` contre `defender`."""
    if attacker is None or defender is None:
        return 1.0
    values = [_mult(attacker.type_1, defender, chart)]
    if attacker.type_2 is not None:
        values.append(_mult(attacker.type_2, defender, chart))
    return max(values)


def _accuracy(move) -> float:
    try:
        acc = float(_attr(move, "accuracy", 1.0))
    except (TypeError, ValueError):
        acc = 1.0
    return float(np.clip(acc, 0.0, 1.0))


def _category(move) -> str:
    return getattr(_attr(move, "category"), "name", "") or ""


def _is_stab(move, attacker) -> bool:
    return attacker is not None and move.type in (attacker.type_1, attacker.type_2)


def _move_score(move, attacker, defender, chart) -> float:
    """Dégâts relatifs estimés d'une attaque : puissance x efficacité x STAB x précision."""
    if _category(move) == "STATUS":
        return 0.0
    bp = (_attr(move, "base_power", 0) or 0)
    score = (bp / 100) * _mult(move.type, defender, chart)
    score *= 1.0 - immunity_fraction(move.type, _attr(move, "priority", 0), defender)
    score *= 1.5 if _is_stab(move, attacker) else 1.0
    score *= _accuracy(move)
    return float(min(score, 4.0))


def _best_score(mon, defender, chart) -> float:
    """Meilleur score d'attaque connue de `mon` contre `defender`."""
    if mon is None or defender is None:
        return 0.0
    moves = getattr(mon, "moves", None) or {}
    scores = [_move_score(m, mon, defender, chart) for m in moves.values()]
    return max(scores) if scores else 0.0


def _boosts(mon) -> list:
    if mon is None:
        return [0.0] * len(BOOST_STATS)
    return [mon.boosts.get(stat, 0) / 6 for stat in BOOST_STATS]


def _base_stats(mon) -> list:
    if mon is None:
        return [0.0] * len(BASE_STATS)
    stats = mon.base_stats or {}
    return [min(stats.get(s, 0) / 150, 4.0) for s in BASE_STATS]


def _speed_ratio(mon, other) -> float:
    if mon is None or other is None:
        return 1.0
    try:
        ratio = mon.base_stats["spe"] / max(other.base_stats["spe"], 1)
    except (KeyError, TypeError):
        ratio = 1.0
    return float(np.clip(ratio, 0.0, 4.0))


def _hazards(conditions) -> list:
    names = {getattr(k, "name", str(k)): v for k, v in (conditions or {}).items()}
    return [
        1.0 if "STEALTH_ROCK" in names else 0.0,
        min(float(names.get("SPIKES", 0)), 3.0) / 3,
        min(float(names.get("TOXIC_SPIKES", 0)), 2.0) / 2,
        1.0 if "STICKY_WEB" in names else 0.0,
    ]


def _weather(battle) -> list:
    names = {getattr(k, "name", str(k)) for k in (getattr(battle, "weather", None) or {})}
    return [
        1.0 if names & {"SUNNYDAY", "DESOLATELAND"} else 0.0,
        1.0 if names & {"RAINDANCE", "PRIMORDIALSEA"} else 0.0,
        1.0 if "SANDSTORM" in names else 0.0,
        1.0 if names & {"SNOW", "HAIL"} else 0.0,
    ]


PROTECT_IDS = {"protect", "detect", "kingsshield", "spikyshield", "banefulbunker",
               "obstruct", "silktrap", "burningbulwark", "endure"}


def _turn_blocks(log, n=4):
    """Découpe le journal en tours : blocks[0] = tour en cours (jusqu'ici), blocks[1] = tour précédent...
    Chaque bloc est dans l'ordre chronologique."""
    blocks, cur = [], []
    for msg in reversed(log):
        if len(msg) > 1 and msg[1] == "turn":
            cur.reverse()
            blocks.append(cur)
            cur = []
            if len(blocks) >= n:
                break
        else:
            cur.append(msg)
    return blocks


def _norm_id(text) -> str:
    return "".join(ch for ch in str(text).lower() if ch.isalnum())


def _history_flags(battle):
    """(streak Protect 0/0.5/1, mon dernier coup a échoué, l'adversaire s'est protégé), lus dans le journal.
    Renvoie (0, 0, 0) si le journal n'est pas disponible."""
    try:
        log = getattr(battle, "_replay_data", None)
        role = battle.player_role
        if not isinstance(log, list) or role is None:
            return 0.0, 0.0, 0.0
        opp = "p2" if role == "p1" else "p1"
        blocks = _turn_blocks(log)

        # série de Protect (tours précédents, du plus récent au plus ancien)
        streak = 0
        for block in blocks[1:]:
            used = failed = switched = False
            for msg in block:
                if len(msg) < 3 or not str(msg[2]).startswith(role):
                    continue
                if msg[1] == "move" and len(msg) > 3:
                    used = _norm_id(msg[3]) in PROTECT_IDS
                elif msg[1] == "-fail":
                    failed = True
                elif msg[1] in ("switch", "drag"):
                    switched = True
            if used and not failed and not switched:
                streak += 1
            else:
                break

        # mon dernier coup a-t-il échoué ? (tour en cours si j'ai déjà joué, sinon le précédent)
        my_fail = 0.0
        for block in blocks[:2]:
            moves = [i for i, m in enumerate(block)
                     if len(m) > 3 and m[1] == "move" and str(m[2]).startswith(role)]
            if moves:
                last = moves[-1]
                for m in block[last + 1:]:
                    if len(m) > 2 and m[1] == "move":
                        break
                    if len(m) > 2 and m[1] == "-fail" and str(m[2]).startswith(role) and len(m) <= 4:
                        my_fail = 1.0
                break

        # l'adversaire s'est-il protégé à son dernier coup ?
        opp_protect = 0.0
        for block in blocks[:2]:
            moves = [m for m in block
                     if len(m) > 3 and m[1] == "move" and str(m[2]).startswith(opp)]
            if moves:
                opp_protect = 1.0 if _norm_id(moves[-1][3]) in PROTECT_IDS else 0.0
                break
        return min(streak, 2) / 2, my_fail, opp_protect
    except Exception:
        return 0.0, 0.0, 0.0


# ----------------------------------------------------------------------------
def embed_battle(battle: AbstractBattle) -> np.ndarray:
    chart = GenData.from_gen(battle.gen).type_chart
    me = battle.active_pokemon
    opp = battle.opponent_active_pokemon

    # 1) Mes 4 attaques (28) ---------------------------------------------------
    move_features = []
    immunities = [0.0] * 4
    available = list(battle.available_moves)[:4]
    for i in range(4):
        if i < len(available):
            move = available[i]
            cat = _category(move)
            imm = immunity_fraction(move.type, _attr(move, "priority", 0), opp)
            immunities[i] = imm
            move_features += [
                ((_attr(move, "base_power", 0) or 0)) / 100,
                _mult(move.type, opp, chart) * (1.0 - imm),
                1.0 if _is_stab(move, me) else 0.0,
                1.0 if cat == "PHYSICAL" else 0.0,
                1.0 if cat == "SPECIAL" else 0.0,
                _accuracy(move),
                float(np.clip((_attr(move, "priority", 0) or 0) / 3, -1.0, 1.0)),
            ]
        else:
            move_features += [-1.0, 1.0, 0.0, 0.0, 0.0, 0.0, 0.0]  # emplacement vide

    # 2) Stats de base et boosts des deux actifs (20) --------------------------
    base_stats = _base_stats(me) + _base_stats(opp)
    boosts = _boosts(me) + _boosts(opp)

    # 3) PV des actifs et KO (4) -----------------------------------------------
    my_hp = me.current_hp_fraction if me is not None else 0.0
    opp_hp = opp.current_hp_fraction if opp is not None else 0.0
    fainted_team = len([m for m in battle.team.values() if m.fainted]) / 6
    fainted_opp = len([m for m in battle.opponent_team.values() if m.fainted]) / 6

    # 4) Mes 6 emplacements d'équipe (42) --------------------------------------
    # Même ordre que les actions de switch : l'emplacement i décrit le Pokémon
    # vers lequel l'action de switch i enverrait l'IA.
    slots = np.zeros((6, N_SLOT_FEATURES), dtype=np.float32)
    for i, mon in enumerate(list(battle.team.values())[:6]):
        slots[i] = [
            0.0 if mon.fainted else mon.current_hp_fraction,
            1.0 if mon.active else 0.0,
            _best_type_mult(opp, mon, chart) / 4,        # danger des types adverses sur lui
            _best_type_mult(mon, opp, chart) / 4,        # ses types sur l'adversaire
            _best_score(mon, opp, chart),                # sa meilleure attaque connue
            _speed_ratio(mon, opp),
            1.0 if mon.status is not None else 0.0,
        ]

    # 5) Menace adverse (2) ------------------------------------------------------
    opp_moves = getattr(opp, "moves", None) or {}
    opp_threat = _best_score(opp, me, chart)
    opp_revealed = min(len(opp_moves), 4) / 4

    # 6) Statuts, hazards, météo, méga (15) --------------------------------------
    my_status = 1.0 if (me is not None and me.status is not None) else 0.0
    opp_status = 1.0 if (opp is not None and opp.status is not None) else 0.0
    hazards = _hazards(battle.side_conditions) + _hazards(battle.opponent_side_conditions)
    weather = _weather(battle)
    can_mega = 1.0 if getattr(battle, "can_mega_evolve", False) else 0.0

    return np.concatenate(
        [
            move_features,
            base_stats,
            boosts,
            [my_hp, opp_hp, fainted_team, fainted_opp],
            slots.reshape(-1),
            [opp_threat, opp_revealed],
            [my_status, opp_status],
            hazards,
            weather,
            [can_mega],
            list(_history_flags(battle)),
            immunities,
        ],
        dtype=np.float32,
    )
