@echo off
REM Double-cliquez sur ce fichier (Windows) pour lancer le site SIRAMINA
cd /d "%~dp0"
start http://localhost:8000
python server.py
pause
