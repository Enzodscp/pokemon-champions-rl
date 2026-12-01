"""Talents qui annulent une attaque (lecture du talent adverse si connu, sinon des talents possibles).

Sans dépendance à poke-env : tout est lu de façon tolérante (un attribut manquant = pas d'info).
"""

# type de l'attaque -> talents du défenseur qui l'annulent (ou l'absorbent)
IMMUNE_BY_TYPE = {
    "GROUND": {"levitate", "eartheater"},
    "FIRE": {"flashfire", "wellbakedbody"},
    "WATER": {"waterabsorb", "stormdrain", "dryskin"},
    "ELECTRIC": {"voltabsorb", "lightningrod", "motordrive"},
    "GRASS": {"sapsipper"},
}
# talents qui bloquent les attaques prioritaires (Fake Out, Coup Bas, Vitesse Extrême...)
PRIORITY_BLOCK = {"queenlymajesty", "dazzling", "armortail"}


def _norm(name) -> str:
    return "".join(c for c in str(name).lower() if c.isalnum())


def candidate_abilities(mon) -> list:
    """Talent connu (1 élément) sinon liste des talents possibles ; [] si on ne sait rien."""
    if mon is None:
        return []
    try:
        known = getattr(mon, "ability", None)
    except Exception:
        known = None
    if known:
        return [_norm(known)]
    try:
        possible = getattr(mon, "possible_abilities", None)
    except Exception:
        possible = None
    if isinstance(possible, dict):
        possible = list(possible.values())
    elif isinstance(possible, str):
        possible = [possible]
    try:
        return [_norm(a) for a in (possible or []) if a]
    except TypeError:
        return []


def immunity_fraction(move_type, priority, defender) -> float:
    """0.0 (aucun talent possible n'annule l'attaque) à 1.0 (talent connu qui l'annule)."""
    cands = candidate_abilities(defender)
    if not cands:
        return 0.0
    tname = getattr(move_type, "name", str(move_type) if move_type is not None else "").upper()
    blockers = IMMUNE_BY_TYPE.get(tname, set())
    try:
        prio = float(priority or 0)
    except (TypeError, ValueError):
        prio = 0.0
    n = sum(1 for a in cands if a in blockers or (prio > 0 and a in PRIORITY_BLOCK))
    return n / len(cands)
