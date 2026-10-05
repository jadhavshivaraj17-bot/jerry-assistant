@echo off
set "PY="
where py >nul 2>&1 && set "PY=py"
if not defined PY (
  where python >nul 2>&1 && set "PY=python"
)
if not defined PY goto :nopython
"%PY%" -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)" >nul 2>&1
if errorlevel 1 goto :nopython

powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-relay.ps1"
echo.
echo The relay stopped. You can close this window.
pause
exit /b 0

:nopython
echo Python 3.12 is not installed. JERRY needs Python 3.11 or newer on PATH.
echo Install it with this command, then run this file again:
echo winget install Python.Python.3.12
echo.
pause
exit /b 1
