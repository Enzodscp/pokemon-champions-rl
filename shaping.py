"""Récompense de mise en forme (« shaping ») : boosts de stats, hazards, écrans.

Principe : on définit un POTENTIEL Φ(état) qui estime à quel point la situation est
favorable à cause des boosts et des effets de terrain (pas des PV, déjà couverts
ailleurs). À chaque tour, l'IA reçoit  γ·Φ(nouvel état) − Φ(ancien état).

Pourquoi cette forme ? Elle est « neutre » : les gains s'annulent dans le temps
(somme télescopique). L'IA ne peut donc pas gagner de points en se boostant à
l'infini : un boost n'est récompensé qu'une fois, et perdu (changement de Pokémon,
KO) il est repris. Φ vaut 0 à la fin du combat, ce qui garantit que la meilleure
stratégie reste de gagner. Le shaping ne fait que guider l'apprentissage.

Les valeurs sont réglables dans config.py (SHAPING_*).
"""

import config

BOOST_NAMES = ("atk", "def", "spa", "spd", "spe", "accuracy", "evasion")


def _speed_factor(mon, foe) -> float:
    """Contexte de vitesse : plus lent que l'adversaire -> toucher à la vitesse compte plus ;
    déjà bien plus rapide -> compte moins."""
    try:
        ratio = mon.base_stats["spe"] / max(foe.base_stats["spe"], 1)
    except Exception:
        return 1.0
    if ratio < 0.9:
        return config.SHAPING_SPEED_BEHIND
    if ratio > 1.3:
        return config.SHAPING_SPEED_AHEAD
    return 1.0


def boost_score(mon, foe=None, ref=None) -> float:
    """Valeur des boosts d'un Pokémon actif (négative si ses stats sont baissées).
    `ref` = le Pokémon dont on compare la vitesse à celle de `foe` (contexte de vitesse)."""
    if mon is None:
        return 0.0
    speed = _speed_factor(ref, foe) if (ref is not None and foe is not None) else 1.0
    total = 0.0
    for stat, value in (mon.boosts or {}).items():
        weight = config.SHAPING_BOOST_WEIGHTS.get(stat, 0.0)
        if stat == "spe":
            weight *= speed
        v = max(-6, min(6, value))
        v = v + config.SHAPING_STACK_FACTOR * v * abs(v)  # empilement : convexe
        total += weight * v
    return total


def _side_score(conditions) -> float:
    """Effets de terrain d'un côté : avantages (écrans, vent arrière) moins hazards subis."""
    names = {getattr(k, "name", str(k)): v for k, v in (conditions or {}).items()}
    score = 0.0
    for name, weight in config.SHAPING_SIDE_BONUS.items():
        if name in names:
            score += weight
    for name, (weight, max_layers) in config.SHAPING_HAZARD_PENALTY.items():
        if name in names:
            layers = names[name] if isinstance(names[name], int) and names[name] > 0 else 1
            score -= weight * min(layers, max_layers)
    return score


def _log2_mult(m: float) -> float:
    """Efficacité -> « crans » : x0 = -2, x0.25 = -2, x0.5 = -1, x1 = 0, x2 = +1, x4 = +2."""
    import math
    if m <= 0:
        return -2.0
    return max(-2.0, min(2.0, math.log2(m)))


def matchup_score(battle) -> float:
    """Affinité de types des deux actifs (types + talents d'immunité) : positif si nos types
    touchent mieux que les siens. C'est une partie du potentiel, donc non farmable."""
    try:
        from poke_env.data import GenData
        from abilities import immunity_fraction
        me, opp = battle.active_pokemon, battle.opponent_active_pokemon
        if me is None or opp is None or opp.type_1 is None or me.type_1 is None:
            return 0.0
        chart = GenData.from_gen(battle.gen).type_chart

        def best(att, dfn):
            vals = []
            for t in (att.type_1, att.type_2):
                if t is None:
                    continue
                m = float(t.damage_multiplier(dfn.type_1, dfn.type_2, type_chart=chart))
                vals.append(m * (1.0 - immunity_fraction(t, 0, dfn)))
            return max(vals) if vals else 1.0

        return config.SHAPING_MATCHUP * (_log2_mult(best(me, opp)) - _log2_mult(best(opp, me)))
    except Exception:
        return 0.0


def potential(battle) -> float:
    """Φ : avantage dû aux boosts, aux effets de terrain et à l'affinité de types."""
    if getattr(battle, "finished", False):
        return 0.0
    me, opp = battle.active_pokemon, battle.opponent_active_pokemon
    boosts = boost_score(me, opp, me) - boost_score(opp, me, me)
    field = _side_score(battle.side_conditions) - _side_score(battle.opponent_side_conditions)
    return config.SHAPING_SCALE * (boosts + field + matchup_score(battle))


SCREEN_CATEGORIES = {
    "REFLECT": {"PHYSICAL"},
    "LIGHT_SCREEN": {"SPECIAL"},
    "AURORA_VEIL": {"PHYSICAL", "SPECIAL"},
}


def _id(name) -> str:
    return "".join(c for c in str(name).lower() if c.isalnum())


def _hp_fraction(text):
    """'74/100', '0 fnt', '56/100 par' -> fraction (None si illisible)."""
    try:
        t = str(text)
        if "fnt" in t:
            return 0.0
        cur, rest = t.split("/", 1)
        return float(cur) / float(rest.split()[0])
    except Exception:
        return None


PROTECT_IDS = {"protect", "detect", "kingsshield", "spikyshield", "banefulbunker",
               "obstruct", "silktrap", "burningbulwark", "endure"}


def _screen_categories(battle) -> set:
    cats = set()
    for k in (battle.side_conditions or {}):
        cats |= SCREEN_CATEGORIES.get(getattr(k, "name", str(k)), set())
    return cats


def _move_category(battle, name):
    mon = battle.opponent_active_pokemon
    try:
        cat = mon.moves[_id(name)].category
        return getattr(cat, "name", None)
    except Exception:
        return None


def _my_mon(battle, who):
    """Notre Pokémon désigné par 'p1a: Nom' dans le journal (sinon l'actif)."""
    try:
        name = str(who).split(": ", 1)[1]
        for key, mon in battle.team.items():
            if key.endswith(": " + name) or getattr(mon, "species", None) == name.lower():
                return mon
    except Exception:
        pass
    return battle.active_pokemon


def _move_info(battle, who, move_name):
    """(est une attaque, est STAB) pour un de nos coups ; (True, False) si inconnu."""
    try:
        mon = _my_mon(battle, who)
        mv = mon.moves[_id(move_name)]
        cat = getattr(getattr(mv, "category", None), "name", "")
        damaging = cat != "STATUS"
        stab = damaging and mv.type in (mon.type_1, mon.type_2)
        return damaging, bool(stab)
    except Exception:
        return True, False


class ShapingTracker:
    """Calcule le bonus de mise en forme d'un tour :
    1) potentiel (boosts, hazards, écrans) : gamma*phi' - phi ;
    2) événements lus dans le journal du combat : flinch, attaque adverse ratée,
       méga-évolution, dégâts réduits par un de nos écrans.
    Tout est tolérant : si une info manque, le bonus correspondant vaut 0."""

    def __init__(self, gamma: float = config.GAMMA):
        self.gamma = gamma
        self._state = {}
        self.stats = {"flinch_for": 0, "flinch_against": 0, "opp_miss": 0, "mega": 0,
                      "screen_hits": 0, "recoil": 0, "super_eff": 0, "resisted": 0, "immune": 0,
                      "protect_fail": 0, "protect_wasted": 0, "protect_block": 0,
                      "baton": 0, "baton_empty": 0, "heal": 0,
                      "move_fail": 0, "into_protect": 0, "stab": 0, "statchange": 0, "fakeout": 0}

    def _events(self, st, battle) -> float:
        role = getattr(battle, "player_role", None)
        log = getattr(battle, "_replay_data", None)
        if role is None or not isinstance(log, list):
            return 0.0
        opp = "p2" if role == "p1" else "p1"
        new = log[st["idx"]:]
        st["idx"] = len(log)
        bonus = 0.0
        opp_moves = []
        protect = fail = blocked = False
        baton_move = baton_done = False
        cur_move = None          # notre dernier coup lu dans le journal : (id, attaque ?, STAB ?, déjà crédité ?)
        stab_pending = False
        failed_ids = set()
        prev_mon, prev_frac = st["hp"]
        cur = prev_frac if battle.active_pokemon is prev_mon else None
        for msg in new:
            if not isinstance(msg, list) or len(msg) < 3:
                continue
            kind, who = msg[1], str(msg[2])
            if kind == "cant" and len(msg) > 3 and msg[3] == "flinch":
                if who.startswith(opp):
                    bonus += config.SHAPING_FLINCH_BONUS
                    self.stats["flinch_for"] += 1
                elif who.startswith(role):
                    bonus -= config.SHAPING_FLINCH_BONUS
                    self.stats["flinch_against"] += 1
            elif kind == "-miss" and who.startswith(opp):
                if len(msg) < 4 or str(msg[3]).startswith(role):
                    bonus -= config.SHAPING_MISS_LUCK
                    self.stats["opp_miss"] += 1
            elif kind == "-mega" and who.startswith(role) and not st["mega"]:
                st["mega"] = True
                bonus += config.SHAPING_MEGA_BONUS
                self.stats["mega"] += 1
            elif kind == "move" and who.startswith(opp) and len(msg) > 3:
                opp_moves.append(msg[3])
                cur_move, stab_pending = None, False
            elif kind == "move" and who.startswith(role) and len(msg) > 3:
                mid = _id(msg[3])
                damaging, is_stab = _move_info(battle, who, msg[3])
                cur_move = {"id": mid, "dmg": damaging, "credited": False}
                stab_pending = is_stab
                if mid in PROTECT_IDS:
                    protect = True
                elif mid == "batonpass":
                    baton_move = True
                elif mid == "fakeout":
                    bonus += config.SHAPING_FAKEOUT_TRY
                    self.stats["fakeout"] += 1
            elif kind == "-fail" and who.startswith(role):
                if protect:
                    fail = True
                elif cur_move is not None and len(msg) <= 4:
                    mult = (config.SHAPING_MOVE_FAIL_REPEAT
                            if st["last_fail"] == cur_move["id"] else 1.0)
                    bonus -= config.SHAPING_MOVE_FAIL * mult
                    failed_ids.add(cur_move["id"])
                    self.stats["move_fail"] += 1
                    stab_pending = False
            elif kind == "-activate" and who.startswith(role):
                if any(pid in _id(" ".join(str(x) for x in msg[3:])) for pid in PROTECT_IDS):
                    blocked = True
            elif kind == "-activate" and who.startswith(opp):
                if (cur_move is not None and cur_move["id"] not in PROTECT_IDS
                        and any(pid in _id(" ".join(str(x) for x in msg[3:])) for pid in PROTECT_IDS)):
                    if cur_move["dmg"]:
                        bonus -= config.SHAPING_ATTACK_INTO_PROTECT
                        self.stats["into_protect"] += 1
                    stab_pending = False
            elif kind in ("-boost", "-unboost") and cur_move is not None and not cur_move["credited"]:
                # coup qui change les stats : on monte les nôtres ou on baisse celles de l'adversaire
                if (kind == "-boost" and who.startswith(role)) or (kind == "-unboost" and who.startswith(opp)):
                    cur_move["credited"] = True
                    bonus += config.SHAPING_STATCHANGE_MOVE
                    self.stats["statchange"] += 1
            elif kind in ("switch", "drag"):
                cur_move, stab_pending = None, False
                if not who.startswith(role):
                    continue
                if baton_move:
                    baton_done = True
                cur = _hp_fraction(msg[4]) if len(msg) > 4 else None
            elif kind in ("-damage", "-heal") and who.startswith(role) and len(msg) > 3:
                f = _hp_fraction(msg[3])
                tags = " ".join(str(x) for x in msg[4:]).lower()
                if (kind == "-damage" and cur is not None and f is not None
                        and ("recoil" in tags or "life orb" in tags)):
                    bonus += config.SHAPING_RECOIL_FORGIVE * max(0.0, cur - f) * config.HP_VALUE
                    self.stats["recoil"] += 1
                if (kind == "-heal" and cur is not None and f is not None and f > cur
                        and (not tags.strip() or "drain" in tags or "wish" in tags)):
                    bonus += config.SHAPING_HEAL_BONUS * (f - cur) * config.HP_VALUE
                    self.stats["heal"] += 1
                if f is not None:
                    cur = f
            elif kind == "-damage" and who.startswith(opp) and stab_pending and len(msg) <= 4:
                bonus += config.SHAPING_STAB_BONUS
                stab_pending = False
                self.stats["stab"] += 1
            elif kind == "-supereffective" and who.startswith(opp):
                bonus += config.SHAPING_SUPER_EFFECTIVE
                self.stats["super_eff"] += 1
            elif kind == "-resisted" and who.startswith(opp):
                bonus += config.SHAPING_RESISTED
                self.stats["resisted"] += 1
            elif kind == "-immune" and who.startswith(opp):
                bonus += config.SHAPING_IMMUNE
                self.stats["immune"] += 1

        if protect:
            if fail:
                bonus -= config.SHAPING_PROTECT_FAIL
                self.stats["protect_fail"] += 1
            elif blocked:
                bonus += config.SHAPING_PROTECT_BLOCK
                self.stats["protect_block"] += 1
            else:
                bonus -= config.SHAPING_PROTECT_WASTED
                self.stats["protect_wasted"] += 1
        if baton_done and st["bp"] < config.SHAPING_BATON_MAX:
            passed = st["boost"]  # boosts du Pokémon qui vient de passer (mesurés au tour d'avant)
            if passed > 0.3 * config.HP_VALUE:
                bonus += config.SHAPING_BATON_COEF * passed
                st["bp"] += 1
                self.stats["baton"] += 1
            else:
                bonus -= config.SHAPING_BATON_EMPTY
                self.stats["baton_empty"] += 1
        st["boost"] = boost_score(battle.active_pokemon)
        st["last_fail"] = next(iter(failed_ids), None)

        # dégâts évités grâce à nos écrans (catégorie de l'attaque adverse vs écran actif)
        mon = battle.active_pokemon
        frac = getattr(mon, "current_hp_fraction", None)
        if mon is not None and mon is prev_mon and frac is not None and prev_frac is not None:
            drop = prev_frac - frac
            if drop > 0 and opp_moves:
                covered = _screen_categories(battle)
                if covered and any(_move_category(battle, m) in covered for m in opp_moves):
                    bonus += (config.SHAPING_SCREEN_BLOCK * drop * config.HP_VALUE
                              + config.SHAPING_SCREEN_HIT)
                    self.stats["screen_hits"] += 1
        st["hp"] = (mon, frac)
        return bonus

    def bonus(self, key, battle) -> float:
        tag = getattr(battle, "battle_tag", None)
        st = self._state.get(key)
        if st is None or st["tag"] != tag:
            st = {"tag": tag, "phi": 0.0, "idx": 0, "mega": False, "hp": (None, None),
                  "bp": 0, "boost": 0.0, "last_fail": None}
            self._state[key] = st
        phi = potential(battle)
        total = self.gamma * phi - st["phi"]
        try:
            total += config.SHAPING_SCALE * self._events(st, battle)
        except Exception:
            pass  # un bonus d'événement ne doit jamais faire planter l'entraînement
        if getattr(battle, "finished", False):
            self._state.pop(key, None)
        else:
            st["phi"] = phi
        return total
