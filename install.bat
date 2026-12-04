@echo off
rem ============================================================================
rem  Thermal Parser - one-click installer (Windows)
rem  Installs uv and all dependencies into this folder (.tools\, .venv\).
rem  Uses the computer's Python (3.10-3.12) if present, else a private 3.12.
rem  No admin rights needed. Safe to run again.
rem ============================================================================
setlocal EnableExtensions
title Thermal Parser - Setup
echo Thermal Parser setup (v3)
rem Work in the folder this .bat lives in
cd /d "%~dp0"

rem --- Settings ----------------------------------------------------------------
set "TOOLS=%~dp0.tools"
set "UV_INSTALL_DIR=%TOOLS%\uv"
rem Private fallback Python: short, local (non-roaming) path, because deep
rem project paths exceed the 260-char limit and roaming profiles may be on the network
set "UV_PYTHON_INSTALL_DIR=%LOCALAPPDATA%\uv\python"
rem Do not touch the user's PATH
set "UV_NO_MODIFY_PATH=1"
rem Copy instead of hardlink (avoids warnings across drives)
set "UV_LINK_MODE=copy"
set "UV=%UV_INSTALL_DIR%\uv.exe"
rem Fallback version if no suitable system Python is found
rem (3.12 = newest version with wheels for numpy<2, required by the code)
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

rem --- [2/4] Pick Python, install dependencies from pyproject.toml / uv.lock ---
rem Prefer the Python already on this computer. Only 3.10-3.12 qualify:
rem numpy<2 has no wheels for 3.13+.
echo [2/4] Looking for Python 3.10-3.12 on this computer ...
set "SYS_PY="
rem 1) uv's search: PATH, py launcher and Windows registry (system installs only)
set "UV_PYTHON_PREFERENCE=only-system"
for %%V in (3.12 3.11 3.10) do if not defined SYS_PY call :find_with_uv %%V
set "UV_PYTHON_PREFERENCE="
rem 2) fallback: ask the py launcher / python on PATH directly
if not defined SYS_PY call :find_python py
if not defined SYS_PY call :find_python python
if not defined SYS_PY call :show_python_diag

rem (jumps instead of if-blocks: paths like "Program Files (x86)" break blocks)
if not defined SYS_PY goto :no_sys_py
echo       Using system Python: "%SYS_PY%"
set "PY_SPEC=%SYS_PY%"
goto :have_py

:no_sys_py
rem Nothing suitable found: download a private Python (into %LOCALAPPDATA%\uv\python)
echo       None found - installing private Python %PY_VERSION% ...
"%UV%" python install %PY_VERSION% || goto :fail
set "PY_SPEC=%PY_VERSION%"

:have_py

echo       Installing dependencies (may take a few minutes) ...
rem uv recreates .venv automatically if it was built with another Python
"%UV%" sync --python "%PY_SPEC%" || goto :fail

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

rem --- Subroutine: set SYS_PY to a system Python of version %1 (via uv) -------
rem "call" in front avoids cmd's quote-stripping for paths with spaces
:find_with_uv
for /f "delims=" %%P in ('call "%UV%" python find %1 2^>nul') do set "SYS_PY=%%P"
exit /b 0

rem --- Subroutine: print what Python installs exist (helps debugging) --------
:show_python_diag
echo       No Python 3.10-3.12 found. Found instead:
where python 2>nul
py --list-paths 2>nul
exit /b 0

rem --- Subroutine: set SYS_PY if command %1 is Python 3.10-3.12 --------------
rem Prints e.g. "311 C:\Python311\python.exe"; the Windows Store stub prints nothing.
:find_python
for /f "tokens=1,*" %%A in ('%1 -c "import sys; print(sys.version_info[0]*100+sys.version_info[1], sys.executable)" 2^>nul') do (
    if %%A GEQ 310 if %%A LEQ 312 set "SYS_PY=%%B"
)
exit /b 0

:fail
echo.
echo Setup failed - see messages above.
pause
endlocal
exit /b 1
