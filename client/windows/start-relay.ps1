# Starts the local relay next to jerry.exe. Keys come from a .env file in this folder, never from the app package.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$envFile = Join-Path $root ".env"
if (Test-Path $envFile) {
  Get-Content $envFile | ForEach-Object {
    if ($_ -match '^\s*([^#=]+)=(.*)$') {
      Set-Item -Path "Env:$($matches[1].Trim())" -Value $matches[2].Trim().Trim('"')
    }
  }
}
$pidFile = Join-Path $root "relay.pid"
function Start-Child($file, $argList, $work) {
  $child = Start-Process -FilePath $file -ArgumentList $argList -WorkingDirectory $work -PassThru -WindowStyle Hidden
  Set-Content -Path $pidFile -Value $child.Id
  Wait-Process -Id $child.Id
  exit $child.ExitCode
}
$bundled = Join-Path $root "relay.exe"
if (Test-Path $bundled) {
  Start-Child $bundled @() $root
}
$embedded = Join-Path $root "python\python.exe"
$server = Join-Path $root "server"
if ((Test-Path $embedded) -and (Test-Path $server)) {
  $env:PYTHONPATH = $server
  Start-Child $embedded @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8787") $root
}
if (Test-Path $server) {
  $env:PYTHONPATH = $server
}
Start-Child "python" @("-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8787") $(if (Test-Path $server) { $root } else { $root })
