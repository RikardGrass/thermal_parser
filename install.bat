@echo off
rem ============================================================================
rem  Thermal Parser - one-click installer (Windows)
rem  Installs uv, Python and all dependencies LOCALLY into this folder
rem  (.tools\ and .venv\). No admin rights needed. Safe to run again.
rem ============================================================================
setlocal EnableExtensions
title Thermal Parser - Setup
rem Work in the folder this .bat lives in
cd /d "%~dp0"

rem --- Settings: keep uv + Python inside the project folder ------------------
set "TOOLS=%~dp0.tools"
set "UV_INSTALL_DIR=%TOOLS%\uv"
set "UV_PYTHON_INSTALL_DIR=%TOOLS%\python"
rem Do not touch the user's PATH
set "UV_NO_MODIFY_PATH=1"
rem Copy instead of hardlink (avoids warnings across drives)
set "UV_LINK_MODE=copy"
set "UV=%UV_INSTALL_DIR%\uv.exe"
rem Python 3.12: newest version with wheels for numpy<2 (required by the code)
set "PY_VERSION=3.12"

if not exist "%TOOLS%" mkdir "%TOOLS%"
rem Keep .tools out of git without editing the existing .gitignore
if not exist "%TOOLS%\.gitignore" echo *> "%TOOLS%\.gitignore"

rem --- [1/4] Get uv (Python package manager) ---------------------------------
echo [1/4] Checking uv ...
if not exist "%UV%" powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex"
rem Older uv installers put uv.exe into a "bin" subfolder
if not exist "%UV%" if exist "%UV_INSTALL_DIR%\bin\uv.exe" set "UV=%UV_INSTALL_DIR%\bin\uv.exe"
rem Fallback: use a uv that is already installed system-wide
if not exist "%UV%" for /f "delims=" %%U in ('where uv 2^>nul') do if not exist "%UV%" set "UV=%%U"
if not exist "%UV%" (
    echo ERROR: could not install uv. Check internet / proxy, e.g.:
    echo   set HTTPS_PROXY=http://proxy.company.com:8080
    goto :fail
)

rem --- [2/4] Install Python + dependencies from pyproject.toml / uv.lock ------
echo [2/4] Installing Python %PY_VERSION% and dependencies (may take a few minutes) ...
"%UV%" python install %PY_VERSION% || goto :fail
"%UV%" sync --python %PY_VERSION% || goto :fail

rem --- [3/4] Smoke test: load DJI SDK + GUI libraries -------------------------
echo [3/4] Testing ...
".venv\Scripts\python.exe" -c "import tkinter, matplotlib; from thermal_parser import Thermal; Thermal(); print('      OK')"
if errorlevel 1 (
    echo WARNING: test failed. If a DLL could not be loaded, install
    echo   https://aka.ms/vs/17/release/vc_redist.x64.exe
)

rem --- [4/4] Desktop shortcut pointing to start_gui.bat -----------------------
echo [4/4] Creating desktop shortcut ...
rem WindowStyle 7 = start minimized (hides the short-lived console window)
powershell -NoProfile -ExecutionPolicy Bypass -Command ^
  "$d=[Environment]::GetFolderPath('Desktop'); $s=(New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Thermal Parser.lnk'));" ^
  "$s.TargetPath='%~dp0start_gui.bat'; $s.WorkingDirectory='%~dp0'; $s.WindowStyle=7; $s.Save()"

echo.
echo Done. Start with start_gui.bat or the desktop shortcut.
set /p START_NOW="Start now? [Y/n] "
if /i not "%START_NOW%"=="n" call "%~dp0start_gui.bat"
endlocal
exit /b 0

:fail
echo.
echo Setup failed - see messages above.
pause
endlocal
exit /b 1
