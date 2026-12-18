$names = @("MSVCP140.dll", "VCRUNTIME140.dll", "VCRUNTIME140_1.dll")
$missing = @()
foreach ($name in $names) {
  $system = Join-Path $env:WINDIR "System32\$name"
  $here = Join-Path $PSScriptRoot $name
  if (-not (Test-Path $system) -and -not (Test-Path $here)) {
    $missing += $name
  }
}
if ($missing.Count -gt 0) {
  Write-Host "Install the Microsoft Visual C++ 2015-2022 x64 redistributable. Missing: $($missing -join ', ')"
  exit 1
}
Write-Host "Visual C++ runtime DLLs are present."
