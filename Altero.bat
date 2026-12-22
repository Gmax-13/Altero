@echo off
rem Start Altero without a console window. Use Altero-debug.bat to see logs.
cd /d "%~dp0"
if not exist "venv\Scripts\pythonw.exe" (
    echo Altero is not set up yet. Run:  powershell -ExecutionPolicy Bypass -File setup.ps1
    pause
    exit /b 1
)
start "" "venv\Scripts\pythonw.exe" main.py %*
