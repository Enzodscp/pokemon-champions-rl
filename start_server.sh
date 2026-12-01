#!/usr/bin/env bash
# Installe et lance un serveur Pokémon Showdown LOCAL (sans authentification),
# avec le mod "champions". Nécessite git, Node.js >= 18 et npm.
# Sous Windows : lance les mêmes commandes dans Git Bash ou WSL.
set -euo pipefail

DIR="${1:-pokemon-showdown}"

if [ ! -d "$DIR" ]; then
  git clone https://github.com/smogon/pokemon-showdown.git "$DIR"
fi
cd "$DIR"
git pull --ff-only || true      # les formats Champions évoluent à chaque régulation
npm install
[ -f config/config.js ] || cp config/config-example.js config/config.js

echo "Serveur sur http://localhost:8000 (Ctrl+C pour arrêter)"
node pokemon-showdown start --no-security
