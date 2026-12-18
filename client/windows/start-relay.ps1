# Starts the local relay next to jerry.exe. Keys come from a .env file in this folder, never from the app package.
param([switch]$NonInteractive)

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
  Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*([^#=]+)=(.*)$') {
      Set-Item -Path "Env:$($matches[1].Trim())" -Value $matches[2].Trim().Trim('"')
    }
  }
}
$pairFile = Join-Path $root "pair.token"
if (-not (Test-Path $pairFile)) {
  $bytes = New-Object byte[] 24
  [System.Security.Cryptography.RandomNumberGenerator]::Create().GetBytes($bytes)
  $token = [Convert]::ToBase64String($bytes).TrimEnd('=').Replace('+','-').Replace('/','_')
  Set-Content -Path $pairFile -Value $token -NoNewline
}
$env:JERRY_PAIR_TOKEN = (Get-Content $pairFile -Raw).Trim()
$consent = Join-Path $root "allow-lan.consent"
if ($env:JERRY_RELAY_HOST) {
  $bind = $env:JERRY_RELAY_HOST
} elseif ($env:JERRY_PAIR_TOKEN) {
  $bind = "0.0.0.0"
} else {
  $bind = "127.0.0.1"
}
if ((Test-Path $consent) -and $bind -eq "0.0.0.0") {
  $existing = Get-NetFirewallRule -DisplayName "Jerry relay" -ErrorAction SilentlyContinue
  if (-not $existing) {
    New-NetFirewallRule -DisplayName "Jerry relay" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8787 -Profile Private | Out-Null
  }
}
$pidFile = Join-Path $root "relay.pid"
function Start-Child($file, $argList, $work) {
  $child = Start-Process -FilePath $file -ArgumentList $argList -WorkingDirectory $work -PassThru -WindowStyle Hidden
  Set-Content -Path $pidFile -Value $child.Id
  Wait-Process -Id $child.Id
  exit $child.ExitCode
}
$uvicorn = @("-m", "uvicorn", "app.main:app", "--host", $bind, "--port", "8787")
$bundled = Join-Path $root "relay.exe"
if (Test-Path $bundled) {
  Start-Child $bundled @() $root
}
$embedded = Join-Path $root "python\python.exe"
$server = Join-Path $root "server"
if ((Test-Path $embedded) -and (Test-Path $server)) {
  $env:PYTHONPATH = $server
  Start-Child $embedded $uvicorn $root
}
if (Test-Path $server) {
  $env:PYTHONPATH = $server
}
Start-Child "python" $uvicorn $(if (Test-Path $server) { $root } else { $root })
