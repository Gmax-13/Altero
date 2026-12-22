@echo off
rem Start Altero with a console that shows engine logs.
cd /d "%~dp0"
"venv\Scripts\python.exe" main.py %*
pause
