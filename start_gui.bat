@echo off
rem Thermal Parser - start the GUI (run install.bat once before)
cd /d "%~dp0"

rem Installed? (.venv is created by install.bat)
if not exist ".venv\Scripts\pythonw.exe" (
    echo Not installed yet - please run install.bat first.
    pause
    exit /b 1
)

rem pythonw = no console window; "start" returns immediately
start "" ".venv\Scripts\pythonw.exe" "%~dp0gui\thermal_gui.py"
