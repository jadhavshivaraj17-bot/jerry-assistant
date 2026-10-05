# Start the JERRY relay on Windows without Docker.
# Double-click start-relay.bat in this same folder. Leave the window open.

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

$Python = $null
foreach ($name in @("py", "python")) {
    $cmd = Get-Command $name -ErrorAction SilentlyContinue
    if ($cmd) { $Python = $cmd.Source; break }
}
if (-not $Python) {
    Write-Host "Python 3.12 is not installed. JERRY needs Python 3.11 or newer on PATH."
    Write-Host "Install it with this command, then run this file again:"
    Write-Host "winget install Python.Python.3.12"
    exit 1
}

$Venv = Join-Path $env:LOCALAPPDATA "JERRY\relay-venv"
if (-not (Test-Path (Join-Path $Venv "Scripts\python.exe"))) {
    & $Python -m venv $Venv
}
$Pip = Join-Path $Venv "Scripts\pip.exe"
$Uvicorn = Join-Path $Venv "Scripts\uvicorn.exe"
& $Pip install -e "$Root\server"

if (-not $env:JERRY_OWNER_EMAILS) {
    $env:JERRY_OWNER_EMAILS = Read-Host "Type the email you will use to sign in to JERRY"
}
$env:JERRY_RELAY_DEPLOYMENT = "self_hosted"
$env:JERRY_DATABASE_URL = "sqlite:///$($env:LOCALAPPDATA -replace '\\','/')/JERRY/jerry.db"
$env:JERRY_RELAY_DIR = Join-Path $env:LOCALAPPDATA "JERRY\relay"
New-Item -ItemType Directory -Force -Path $env:JERRY_RELAY_DIR | Out-Null

Write-Host "JERRY relay is starting. Leave this window open."
Write-Host "On this laptop the address is http://127.0.0.1:8787"
& $Uvicorn app.main:app --app-dir "$Root\server" --host 0.0.0.0 --port 8787
