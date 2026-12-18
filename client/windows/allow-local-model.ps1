# Ask once before Jerry downloads the small local model used for private mode.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$answer = Read-Host "Download Qwen2.5-1.5B-Instruct (Apache-2.0) for private mode on this laptop? [y/N]"
if ($answer -notin @("y", "Y", "yes", "YES")) {
  Write-Host "No download. Private mode will say a local model is needed."
  exit 0
}
Set-Content -Path (Join-Path $root "allow-local-model.consent") -Value "qwen2.5-1.5b-instruct"
Write-Host "Consent saved. The model downloads the first time private mode needs it."
