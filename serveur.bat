@echo off
title Serveur Showdown (local)
cd /d "%~dp0pokemon-showdown"
if not exist pokemon-showdown (
  echo Dossier pokemon-showdown introuvable dans %~dp0
  pause
  exit /b 1
)
:boucle
echo Serveur Showdown sur http://localhost:8000
node pokemon-showdown start --no-security
echo.
echo Le serveur s'est arrete. Relance dans 3 secondes. Ferme cette fenetre pour quitter.
timeout /t 3 >nul
goto boucle
