"""Équipes pour les formats qui n'en génèrent pas (BSS, VGC...).

Mets des fichiers .txt dans le dossier teams/ : chaque fichier contient une équipe
au format d'export de Showdown (celui que tu obtiens avec "Export" dans le
teambuilder), ou plusieurs équipes séparées par des lignes "=== [format] Nom ===",
comme dans la sauvegarde complète du teambuilder.

À chaque combat, chaque côté tire une équipe du pool au hasard.
"""

import random
import re
from pathlib import Path

try:
    from poke_env.teambuilder import Teambuilder
except ImportError:  # selon la version de poke-env
    from poke_env.teambuilder.teambuilder import Teambuilder

MY_TEAM_FILE = "my_team.txt"
# fichiers .txt du dossier qui ne sont pas des équipes
IGNORED_FILES = {"lisezmoi.txt", "readme.txt", "notes.txt"}


def format_needs_team(battle_format: str) -> bool:
    """Les formats « random » génèrent les équipes côté serveur, les autres non."""
    return "random" not in battle_format


def _normalize(text: str) -> str:
    """Fins de ligne Windows, espaces en fin de ligne, BOM : tout ce qui casse le parsing."""
    text = text.lstrip("﻿").replace("\r\n", "\n").replace("\r", "\n")
    return "\n".join(line.rstrip() for line in text.split("\n"))


def split_export(text: str) -> list:
    """Sépare un fichier en équipes (un seul bloc si pas d'en-têtes '=== ... ===')."""
    parts = re.split(r"^===.*===[ \t]*$", _normalize(text), flags=re.MULTILINE)
    return [p.strip() for p in parts if p.strip()]


def load_team_texts(directory: str) -> list:
    """Renvoie une liste de (nom_de_fichier, texte_d_équipe)."""
    folder = Path(directory)
    if not folder.is_dir():
        raise FileNotFoundError(f"Dossier d'équipes introuvable : {directory}")
    teams = []
    for path in sorted(folder.glob("*.txt")):
        if path.name.lower() in IGNORED_FILES:
            continue
        for text in split_export(path.read_text(encoding="utf-8-sig")):
            teams.append((path.name, text))
    if not teams:
        raise FileNotFoundError(f"Aucun fichier .txt d'équipe dans {directory}")
    return teams


class PoolTeambuilder(Teambuilder):
    """Tire une équipe au hasard dans un pool à chaque combat."""

    def __init__(self, named_texts: list, my_team_weight: int = 1):
        self.names, self.packed, self.weights = [], [], []
        for name, text in named_texts:
            if "Ability:" not in text:
                raise ValueError(
                    f"{name} ne ressemble pas à une équipe Showdown (aucune ligne 'Ability:'). "
                    "Déplace ce fichier hors du dossier d'équipes."
                )
            mons = Teambuilder.parse_showdown_team(text)
            if not 1 <= len(mons) <= 6:
                raise ValueError(f"{name} : {len(mons)} Pokémon trouvés (attendu 1 à 6)")
            self.names.append(name)
            self.packed.append(Teambuilder.join_team(mons))
            self.weights.append(my_team_weight if name == MY_TEAM_FILE else 1)

    def yield_team(self) -> str:
        return random.choices(self.packed, weights=self.weights)[0]


def build_pool(directory, my_team_weight: int = 1):
    """None si aucun dossier n'est donné (formats « random »)."""
    if not directory:
        return None
    return PoolTeambuilder(load_team_texts(directory), my_team_weight)
