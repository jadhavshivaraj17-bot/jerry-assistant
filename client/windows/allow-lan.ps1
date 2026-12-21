# Ask once before opening port 8787 on the private network profile.
$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$answer = Read-Host "Allow Jerry's relay on this private network, port 8787? [y/N]"
if ($answer -notin @("y", "Y", "yes", "YES")) {
  Write-Host "No firewall change. The relay stays unreachable from other devices."
  exit 0
}
$consent = Join-Path $root "allow-lan.consent"
Set-Content -Path $consent -Value "private-8787"
$existing = Get-NetFirewallRule -DisplayName "Jerry relay" -ErrorAction SilentlyContinue
if (-not $existing) {
  New-NetFirewallRule -DisplayName "Jerry relay" -Direction Inbound -Action Allow -Protocol TCP -LocalPort 8787 -Profile Private | Out-Null
}
Write-Host "Allowed on the private profile only. Public networks stay blocked."
