@echo off
setlocal
cd /d "%~dp0"
title IA Pokemon Champions

rem ===== Reglages (modifie ici si besoin) =====
set FORMAT=gen9championsbssregmc
set TEAMS=teams
set NUMENVS=4
set MYWEIGHT=3
rem ============================================

where node >nul 2>nul
if errorlevel 1 (
  echo Node.js est introuvable dans le PATH.
  pause
  exit /b 1
)

if exist "%~dp0..\.venv\Scripts\activate.bat" (
  call "%~dp0..\.venv\Scripts\activate.bat"
) else if exist "%~dp0.venv\Scripts\activate.bat" (
  call "%~dp0.venv\Scripts\activate.bat"
) else (
  echo Environnement .venv introuvable.
  pause
  exit /b 1
)

:menu
cls
echo ==========================================
echo   IA Pokemon Champions - format %FORMAT%
echo ==========================================
echo   1. Demarrer le serveur Showdown
echo   2. Test de verification
echo   3. Entrainer l'IA
echo   4. Evaluer l'IA (taux de victoire)
echo   5. Regarder des combats (log de decisions)
echo   6. Jouer contre l'IA
echo   7. TOUT enchainer (test, 3 paliers d'entrainement, evaluation)
echo   Q. Quitter
echo.
set CHOIX=
set /p CHOIX=Ton choix : 
if /i "%CHOIX%"=="1" goto m1
if /i "%CHOIX%"=="2" goto m2
if /i "%CHOIX%"=="3" goto entrainer
if /i "%CHOIX%"=="4" goto m4
if /i "%CHOIX%"=="5" goto m5
if /i "%CHOIX%"=="6" goto m6
if /i "%CHOIX%"=="7" goto tout
if /i "%CHOIX%"=="Q" exit /b 0
goto menu

:m1
call :SERVEUR
goto fin

:m2
call :SERVEUR || goto fin
python smoke_test.py --format %FORMAT% --teams %TEAMS%
goto fin

:m4
call :SERVEUR || goto fin
call :MODELE || goto fin
python evaluate.py --format %FORMAT% --teams %TEAMS% --model %MODEL% --n-battles 200
goto fin

:m5
call :SERVEUR || goto fin
call :MODELE || goto fin
python watch_battle.py --format %FORMAT% --teams %TEAMS% --model %MODEL% --n-battles 5
goto fin

:m6
call :SERVEUR || goto fin
call :MODELE || goto fin
python play.py --format %FORMAT% --teams %TEAMS% --model %MODEL% --my-team-weight 1
goto fin

:entrainer
call :EQUIPES || goto fin
call :SERVEUR || goto fin
set OPP=
set /p OPP=Adversaire (random / maxpower / heuristic) [heuristic] : 
if "%OPP%"=="" set OPP=heuristic
set STEPS=
set /p STEPS=Nombre de pas [500000] : 
if "%STEPS%"=="" set STEPS=500000
call :TRAIN %OPP% %STEPS%
goto fin

:tout
call :EQUIPES || goto fin
call :SERVEUR || goto fin
echo.
echo [1/5] Test de verification
python smoke_test.py --format %FORMAT% --teams %TEAMS% || goto erreur
echo.
echo [2/5] Palier 1 : adversaire random
call :TRAIN random 300000 || goto erreur
echo.
echo [3/5] Palier 2 : adversaire maxpower
call :TRAIN maxpower 500000 || goto erreur
echo.
echo [4/5] Palier 3 : adversaire heuristic
call :TRAIN heuristic 1000000 || goto erreur
echo.
echo [5/5] Evaluation
python evaluate.py --format %FORMAT% --teams %TEAMS% --model models/ppo_bss --n-battles 200
goto fin

:erreur
echo.
echo Une etape a echoue : lis le message ci-dessus. Le modele deja entraine est conserve dans models\
goto fin

:fin
echo.
pause
goto menu

rem ---------------- sous-programmes ----------------

:TRAIN
set RESUME=
if exist models\ppo_bss.zip set RESUME=--resume models/ppo_bss
if not defined RESUME if exist models\ppo_champions.zip set RESUME=--resume models/ppo_champions
python train.py --format %FORMAT% --teams %TEAMS% --my-team-weight %MYWEIGHT% --opponent %1 --timesteps %2 --num-envs %NUMENVS% %RESUME% --save models/ppo_bss
exit /b %errorlevel%

:MODELE
set MODEL=models/ppo_champions
if exist models\ppo_bss.zip set MODEL=models/ppo_bss
if not exist %MODEL%.zip goto modele_absent
echo Modele utilise : %MODEL%
exit /b 0
:modele_absent
echo Aucun modele trouve dans models\
exit /b 1

:EQUIPES
if not exist "%TEAMS%\my_team.txt" goto equipes_absente
set NBTEAMS=0
for /f %%i in ('dir /b "%TEAMS%\*.txt" 2^>nul ^| find /c /v ""') do set NBTEAMS=%%i
if %NBTEAMS% GEQ 4 exit /b 0
echo.
echo ATTENTION : seulement %NBTEAMS% equipe dans le dossier %TEAMS%.
echo Avec si peu d'equipes, l'IA ne s'entraine que sur des matchs miroirs.
echo Ajoute des equipes meta dans ce dossier pour de meilleurs resultats.
set REP=
set /p REP=Continuer quand meme ? [o/N] : 
if /i "%REP%"=="o" exit /b 0
exit /b 1
:equipes_absente
echo %TEAMS%\my_team.txt est introuvable.
exit /b 1

:SERVEUR
powershell -NoProfile -Command "try{(New-Object Net.Sockets.TcpClient('localhost',8000)).Close();exit 0}catch{exit 1}"
if not errorlevel 1 goto serveur_ok
echo Demarrage du serveur dans une nouvelle fenetre...
start "Serveur Showdown" "%~dp0serveur.bat"
set ESSAIS=0
:attente
timeout /t 2 >nul
powershell -NoProfile -Command "try{(New-Object Net.Sockets.TcpClient('localhost',8000)).Close();exit 0}catch{exit 1}"
if not errorlevel 1 goto serveur_pret
set /a ESSAIS+=1
if %ESSAIS% LSS 20 goto attente
echo Le serveur ne repond pas apres 40 secondes.
exit /b 1
:serveur_ok
echo Serveur deja en marche.
exit /b 0
:serveur_pret
echo Serveur pret.
exit /b 0
