# Starts the local relay next to jerry.exe. Keys come from a .env file in this folder, never from the app package.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
  Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*([^#=]+)=(.*)$') {
      Set-Item -Path "Env:$($matches[1].Trim())" -Value $matches[2].Trim()
    }
  }
}
$bundled = Join-Path $root "relay.exe"
if (Test-Path $bundled) {
  & $bundled
  exit $LASTEXITCODE
}
$server = Join-Path $root "server"
if (Test-Path $server) {
  Set-Location $server
}
python -m uvicorn app.main:app --host 127.0.0.1 --port 8787
