@echo off
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0start-relay.ps1"
echo.
echo The relay stopped. You can close this window.
pause
