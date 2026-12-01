"""Mise en forme lisible des décisions de l'IA (sans dépendance à torch)."""

from collections import Counter

from poke_env.data import GenData

from features import _category, _mult


def describe_order(order):
    """Renvoie (type, texte, nom) : type vaut 'attaque', 'statut', 'switch' ou 'autre'."""
    target = getattr(order, "order", None)
    if target is not None and hasattr(target, "base_power"):
        kind = "statut" if _category(target) == "STATUS" else "attaque"
        text = f"{target.id}"
        if getattr(order, "mega", False):
            text += " + méga-évolution"
        return kind, text, target.id
    if target is not None and hasattr(target, "species"):
        return "switch", f"switch vers {target.species}", target.species
    return "autre", str(getattr(order, "message", order)), None


def mon_line(mon) -> str:
    if mon is None:
        return "aucun"
    hp = round(100 * mon.current_hp_fraction)
    parts = [f"{mon.species} {hp}%"]
    if mon.status is not None:
        parts.append(getattr(mon.status, "name", str(mon.status)).lower())
    boosts = {k: v for k, v in (mon.boosts or {}).items() if v}
    if boosts:
        parts.append(" ".join(f"{k}{v:+d}" for k, v in boosts.items()))
    return ", ".join(parts)


def format_turn(battle, order, info=None):
    """Texte d'un tour + (type, nom) de la décision pour les statistiques."""
    chart = GenData.from_gen(battle.gen).type_chart
    me, opp = battle.active_pokemon, battle.opponent_active_pokemon

    lines = [f"Tour {battle.turn}",
             f"  moi        : {mon_line(me)}",
             f"  adversaire : {mon_line(opp)}"]

    moves = []
    for m in battle.available_moves:
        bp = m.base_power or 0
        mult = _mult(m.type, opp, chart) if (opp is not None and bp) else None
        label = f"{m.id}"
        if bp:
            label += f" ({m.type.name.lower()}, {bp}"
            label += f", x{mult:g})" if mult is not None else ")"
        elif _category(m) == "STATUS":
            label += " (statut)"
        moves.append(label)
    lines.append("  attaques   : " + (", ".join(moves) if moves else "aucune"))
    switches = [m.species for m in battle.available_switches]
    lines.append("  switchs    : " + (", ".join(switches) if switches else "aucun"))

    kind, text, name = describe_order(order)
    decision = f"  CHOIX      : {text}"
    if info:
        value, prob = info
        decision += f"   [certitude {prob:.0%}, avantage estimé {value:+.0f}]"
    lines.append(decision)
    return "\n".join(lines), kind, name


class DecisionStats:
    """Compte ce que fait l'IA sur l'ensemble des combats observés."""

    def __init__(self):
        self.kinds = Counter()
        self.names = Counter()

    def add(self, kind, name):
        self.kinds[kind] += 1
        if name and kind != "switch":
            self.names[name] += 1

    def summary(self) -> str:
        total = sum(self.kinds.values()) or 1
        pct = lambda k: 100 * self.kinds[k] / total
        top = ", ".join(f"{n} ({c})" for n, c in self.names.most_common(8))
        return (f"{total} décisions : {pct('attaque'):.0f} % attaques, "
                f"{pct('statut'):.0f} % capacités de statut, {pct('switch'):.0f} % switchs.\n"
                f"Capacités les plus utilisées : {top or 'aucune'}")
