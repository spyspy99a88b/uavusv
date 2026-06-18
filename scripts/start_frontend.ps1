$ErrorActionPreference = "Stop"
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:LC_ALL = "C.UTF-8"
$env:LANG = "C.UTF-8"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location (Join-Path $Root "frontend")
$FrontendPort = $env:ASW_FRONTEND_PORT
if ([string]::IsNullOrWhiteSpace($FrontendPort)) {
  $FrontendPort = "5173"
}
if (!(Test-Path "node_modules")) {
  npm.cmd install
}
npm.cmd run dev -- --port $FrontendPort
