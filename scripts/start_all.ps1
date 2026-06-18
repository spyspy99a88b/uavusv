$ErrorActionPreference = "Stop"
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::InputEncoding = [System.Text.UTF8Encoding]::new($false)
[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$env:PYTHONUTF8 = "1"
$env:PYTHONIOENCODING = "utf-8"
$env:LC_ALL = "C.UTF-8"
$env:LANG = "C.UTF-8"

$Root = Split-Path -Parent $PSScriptRoot
$BackendScript = Join-Path $PSScriptRoot "start_backend.ps1"
$FrontendScript = Join-Path $PSScriptRoot "start_frontend.ps1"
$EnvName = $env:ASW_CONDA_ENV
$HostExecutable = (Get-Process -Id $PID).Path

if ([string]::IsNullOrWhiteSpace($EnvName)) {
  $EnvName = "asw_sim"
}

if (!(Test-Path $BackendScript)) {
  throw "Cannot find backend startup script: $BackendScript"
}

if (!(Test-Path $FrontendScript)) {
  throw "Cannot find frontend startup script: $FrontendScript"
}

function Get-AvailablePort {
  param(
    [int]$PreferredPort,
    [int]$MaxPort,
    [string]$ExpectedCommand,
    [string]$ServiceName
  )

  for ($port = $PreferredPort; $port -le $MaxPort; $port++) {
    $listeners = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)
    if ($listeners.Count -eq 0) {
      return $port
    }

    $stoppedProjectProcess = $false
    foreach ($listener in $listeners) {
      $process = Get-CimInstance Win32_Process -Filter "ProcessId = $($listener.OwningProcess)" -ErrorAction SilentlyContinue
      if ($process -and $process.CommandLine -like "*$ExpectedCommand*") {
        Write-Host "Stopping previous $ServiceName process on port $port (PID $($listener.OwningProcess)) ..."
        Stop-Process -Id $listener.OwningProcess -Force
        $stoppedProjectProcess = $true
      }
    }

    if ($stoppedProjectProcess) {
      Start-Sleep -Milliseconds 800
      if (-not (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue)) {
        return $port
      }
    }

    $ownerText = ($listeners | ForEach-Object {
      $process = Get-CimInstance Win32_Process -Filter "ProcessId = $($_.OwningProcess)" -ErrorAction SilentlyContinue
      if ($process) {
        "PID $($_.OwningProcess): $($process.Name)"
      } else {
        "stale/inaccessible PID $($_.OwningProcess)"
      }
    }) -join ", "
    Write-Warning "$ServiceName port $port is unavailable ($ownerText). Trying the next port."
  }

  throw "No available $ServiceName port found in range $PreferredPort-$MaxPort."
}

$BackendPort = Get-AvailablePort `
  -PreferredPort 8001 `
  -MaxPort 8010 `
  -ExpectedCommand "backend.main:app" `
  -ServiceName "backend"
$FrontendPort = Get-AvailablePort `
  -PreferredPort 5173 `
  -MaxPort 5182 `
  -ExpectedCommand "vite" `
  -ServiceName "frontend"

$env:ASW_BACKEND_PORT = "$BackendPort"
$env:ASW_FRONTEND_PORT = "$FrontendPort"
$env:VITE_SIM_WS_URL = "ws://127.0.0.1:$BackendPort/ws/simulation"

if ($BackendPort -ne 8001 -or $FrontendPort -ne 5173) {
  Write-Host ""
  Write-Warning "Default ports are occupied. This run will use backend $BackendPort and frontend $FrontendPort."
  Write-Host ""
}

Write-Host "Project root: $Root"
Write-Host "Conda env: $EnvName"
Write-Host "PowerShell host: $HostExecutable"
Write-Host "Starting backend at http://127.0.0.1:$BackendPort ..."
Start-Process $HostExecutable `
  -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$BackendScript`"" `
  -WorkingDirectory $Root `
  -WindowStyle Normal

Start-Sleep -Seconds 3

Write-Host "Starting frontend at http://127.0.0.1:$FrontendPort ..."
Start-Process $HostExecutable `
  -ArgumentList "-NoExit", "-ExecutionPolicy", "Bypass", "-File", "`"$FrontendScript`"" `
  -WorkingDirectory $Root `
  -WindowStyle Normal

$backendReady = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
  try {
    $response = Invoke-RestMethod "http://127.0.0.1:$BackendPort/health" -TimeoutSec 1
    if ($response.status -eq "ok") {
      $backendReady = $true
      break
    }
  } catch {
    Start-Sleep -Milliseconds 500
  }
}

if (!$backendReady) {
  throw "Backend did not start successfully on port $BackendPort. Check the backend PowerShell window for errors."
}

$frontendReady = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
  try {
    $response = Invoke-WebRequest "http://127.0.0.1:$FrontendPort" -UseBasicParsing -TimeoutSec 1
    if ($response.StatusCode -eq 200) {
      $frontendReady = $true
      break
    }
  } catch {
    Start-Sleep -Milliseconds 500
  }
}

if (!$frontendReady) {
  throw "Frontend did not start successfully. Check the frontend PowerShell window for errors."
}

Write-Host ""
Write-Host "Done. Open http://127.0.0.1:$FrontendPort in your browser."
Write-Host "Backend API: http://127.0.0.1:$BackendPort"
Write-Host "WebSocket: ws://127.0.0.1:$BackendPort/ws/simulation"
Start-Process "http://127.0.0.1:$FrontendPort"
