@echo off

REM Lancer le serveur
start "" "C:\Users\Maxime\Documents\Darija\App\lancer.bat"

REM Attendre quelques secondes que le serveur démarre
timeout /t 3 /nobreak >nul

REM Ouvrir Firefox sur le serveur
start "" "C:\Program Files\Mozilla Firefox\firefox.exe" http://127.0.0.1:5000/
