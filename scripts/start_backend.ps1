$ErrorActionPreference = "Stop"
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:LC_ALL = "C.UTF-8"
$env:LANG = "C.UTF-8"

$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$EnvName = $env:ASW_CONDA_ENV
if ([string]::IsNullOrWhiteSpace($EnvName)) {
  $EnvName = "asw_sim"
}
$BackendPort = $env:ASW_BACKEND_PORT
if ([string]::IsNullOrWhiteSpace($BackendPort)) {
  $BackendPort = "8001"
}

$ActivateBat = "C:\Users\user\Anaconda3\Scripts\activate.bat"
if (!(Test-Path $ActivateBat)) {
  throw "Cannot find Conda activate.bat: $ActivateBat"
}

cmd /c "chcp 65001 > nul && call `"$ActivateBat`" $EnvName && set `"PYTHONUTF8=1`" && set `"PYTHONIOENCODING=utf-8`" && python -m pip install -r requirements.txt && python -m uvicorn backend.main:app --host 127.0.0.1 --port $BackendPort --reload"
