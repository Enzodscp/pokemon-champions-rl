"""Réglages communs à tous les scripts.

Les IDs de formats viennent de config/formats.ts du dépôt smogon/pokemon-showdown
(mod "champions"). Pour changer de format, utilise l'option --format des scripts.
"""

# --- Formats Champions disponibles côté Showdown -----------------------------
# Singles, équipes aléatoires générées par le serveur (aucune équipe à fournir)
FORMAT_RANDOM_SINGLES = "gen9championsrandombattle"
# Doubles, équipes aléatoires (pas encore géré par ce projet, voir README)
FORMAT_RANDOM_DOUBLES = "gen9championsrandomdoublesbattle"
# Formats "cartouche" : nécessitent une équipe fournie (phase 2, voir README)
FORMAT_BSS_REG_MC = "gen9championsbssregmc"
FORMAT_VGC_REG_MC = "gen9championsvgc2026regmc"

DEFAULT_FORMAT = FORMAT_RANDOM_SINGLES

# --- Observation / actions ----------------------------------------------------
# Doit correspondre à la taille du vecteur renvoyé par features.embed_battle
N_FEATURES = 118   # v9 : +6 (échec du dernier coup, Protect adverse, immunités de talent) ; v8 = 112, v2 = 111

# --- Récompenses de base (v6 : échelle x4, victoire = 100) -------------------
# Repère : _U = la valeur d'une barre de PV complète. Tous les bonus ci-dessous sont
# exprimés en « fraction de barre de PV » x _U, donc changer HP_VALUE les met tous à l'échelle.
HP_VALUE = 4.0        # variation de PV (par barre complète)
FAINTED_VALUE = 8.0   # KO d'un Pokémon (adverse: +, allié: -)
STATUS_VALUE = 2.0    # statut infligé / subi
VICTORY_VALUE = 100.0 # victoire / défaite (mets 150 pour encore plus d'accent sur gagner)
_U = HP_VALUE

# --- Fichiers -----------------------------------------------------------------
MODELS_DIR = "models"
DEFAULT_MODEL_PATH = "models/ppo_champions"

# --- Mise en forme de la récompense (voir shaping.py) -------------------------
GAMMA = 0.99          # doit rester égal au gamma de PPO (train.py)
SHAPING_SCALE = 1.0   # 0 = désactivé ; 2.0 = tous les bonus ci-dessous doublés

# Valeur d'UN cran de boost, par stat (en barres de PV). Iron Defense (+2 def) ~ 0.30 barre.
SHAPING_BOOST_WEIGHTS = {
    "atk": 0.3 * _U, "spa": 0.3 * _U, "spe": 0.3 * _U,   # v9 : x1.5 (Danse Lames, Vent Glace...)
    "def": 0.2 * _U, "spd": 0.2 * _U,
    "accuracy": 0.05 * _U, "evasion": 0.05 * _U,
}
# Empilement : +1 -> x1.1, +2 -> x2.4, +6 -> x9.6 la valeur d'un cran. 0 = linéaire.
SHAPING_STACK_FACTOR = 0.1

# Avantages d'un côté tant qu'ils sont actifs. Les écrans valent PEU à la pose :
# leur vraie valeur vient des coups qu'ils bloquent (SHAPING_SCREEN_* plus bas).
SHAPING_SIDE_BONUS = {
    "REFLECT": 0.15 * _U, "LIGHT_SCREEN": 0.15 * _U, "AURORA_VEIL": 0.2 * _U,
    "TAILWIND": 0.3 * _U,
}

# Hazards : (pénalité par couche pour le côté qui les subit, nombre de couches maximum)
SHAPING_HAZARD_PENALTY = {
    "STEALTH_ROCK": (0.3 * _U, 1),
    "SPIKES": (0.15 * _U, 3),
    "TOXIC_SPIKES": (0.25 * _U, 2),
    "STICKY_WEB": (0.2 * _U, 1),
}

# --- Bonus d'ÉVÉNEMENTS (ponctuels, lus dans le journal du combat) -------------
# Écrans : quand une attaque de la bonne catégorie (Reflect = physique, Light Screen = spécial,
# Voile Aurore = les deux) nous touche sous écran :
SHAPING_SCREEN_BLOCK = 0.9       # part des dégâts évités qui est récompensée (garde < 1 !)
SHAPING_SCREEN_HIT = 0.15 * _U   # + bonus fixe par coup bloqué
# Flinch infligé (+) / subi (-) :
SHAPING_FLINCH_BONUS = 0.8 * _U
# Méga-évolution, une fois par combat :
SHAPING_MEGA_BONUS = 0.4 * _U
# Attaque adverse qui nous rate : malus (retire une partie de la chance du résultat) :
SHAPING_MISS_LUCK = 0.25 * _U
# Contrecoup (Flare Blitz, Orbe Vie...) : part des PV perdus qui nous est « remboursée » :
SHAPING_RECOIL_FORGIVE = 0.7
# Nos attaques selon l'efficacité :
SHAPING_SUPER_EFFECTIVE = 0.2 * _U
SHAPING_RESISTED = -0.1 * _U
SHAPING_IMMUNE = -0.8 * _U

# --- Protect / Relais / Soins (v8) ---------------------------------------------
SHAPING_PROTECT_FAIL = 2.5 * _U     # Protect qui ÉCHOUE (utilisé plusieurs fois d'affilée) : gros malus
SHAPING_PROTECT_WASTED = 0.8 * _U   # Protect réussi mais l'adversaire n'a rien tenté sur nous : malus
SHAPING_PROTECT_BLOCK = 0.25 * _U   # Protect qui bloque vraiment une action adverse : petit bonus
SHAPING_BATON_COEF = 0.6            # Relais : bonus = coef x valeur des boosts passés (déjà convexe : le cumul compte)
SHAPING_BATON_EMPTY = 0.3 * _U      # Relais sans aucun boost à passer : petit malus
SHAPING_BATON_MAX = 2               # nombre de Relais récompensés par combat (anti-farm)
SHAPING_HEAL_BONUS = 0.15           # soins par attaque (Recover, Roost, drain...) : +15 % du soin, EN PLUS des PV récupérés

# --- v9 : échecs, STAB, changements de stats, Fake Out, affinité de types -------
SHAPING_MOVE_FAIL = 1.0 * _U          # un de nos coups échoue (« But it failed ») : Pics Toxik en trop, Coup Bas inutile...
SHAPING_MOVE_FAIL_REPEAT = 2.0        # multiplicateur si le MÊME coup avait déjà échoué au tour précédent
SHAPING_ATTACK_INTO_PROTECT = 0.6 * _U  # on attaque dans le Protect adverse
SHAPING_STAB_BONUS = 0.15 * _U        # attaque STAB qui touche
SHAPING_STATCHANGE_MOVE = 0.15 * _U   # attaque/coup qui modifie les stats (Danse Lames, Vent Glace...) et y arrive
SHAPING_FAKEOUT_TRY = 0.15 * _U       # on tente Fake Out (en plus du bonus de flinch si ça marche)
SHAPING_MATCHUP = 0.25 * _U           # affinité de types (potentiel) : par « cran » d'efficacité (x2 = 1 cran)
# Vitesse selon le contexte : si l'adversaire est plus rapide, ralentir/accélérer vaut plus
SHAPING_SPEED_BEHIND = 1.5            # on est plus lent (vitesse de base < 90 % de l'adversaire)
SHAPING_SPEED_AHEAD = 0.6             # on est déjà bien plus rapide (> 130 %)
