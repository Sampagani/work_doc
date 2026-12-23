@echo off
rem Demarre Medical Soft avec le vrai serveur. Fermez cette fenetre pour arreter.
chcp 65001 >nul
cd /d "%~dp0"
set PYTHON=python
if exist "venv\Scripts\python.exe" set PYTHON=venv\Scripts\python.exe
if exist "..\venv\Scripts\python.exe" set PYTHON=..\venv\Scripts\python.exe
"%PYTHON%" -m django serve --settings=config.settings --pythonpath=. %*
pause
