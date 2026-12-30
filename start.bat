@echo off
rem Monetly direkt aus dem Quellcode starten (zum Entwickeln). Braucht Python 3.11 oder neuer.
cd /d "%~dp0"
if not exist .venv py -3 -m venv .venv
.venv\Scripts\python -m pip install -q -r requirements.txt
rem Eigener Testordner, damit beim Entwickeln nie die echten Daten benutzt werden
set "MONETLY_HOME=%LOCALAPPDATA%\Monetly-Entwicklung"
.venv\Scripts\python main.py
