# Start the four isolated Session 12 demo processes detached from the host shell.
# Use stop_demo.ps1 to stop only these ports. No production service is touched.
[CmdletBinding()]
param()

$ErrorActionPreference = 'Stop'
$APP  = 'D:\IMP\w-product-demo\projects\integrated-market-platform'
$PY   = 'D:\IMP\IMP-PORTABLE-20261010-112922-939c2b57\projects\integrated-market-platform\.venv\Scripts\python.exe'
$NODE = 'C:\Program Files\nodejs\node.exe'
$ROOT = 'E:\IMP\Closeout\stock-paper-20261125\product-demo-final'
$LOGS = Join-Path $ROOT 'logs'
New-Item -ItemType Directory -Path $LOGS -Force | Out-Null

$ports = @(8791, 8792, 5181, 5182)
foreach ($port in $ports) {
  $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  foreach ($listener in $listeners) {
    Write-Host "stopping stale listener on $port (pid $($listener.OwningProcess))"
    Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
  }
}
Start-Sleep -Milliseconds 800

function Start-DemoProcess {
  param([string] $Name, [string] $File, [string[]] $Arguments, [string] $WorkDir)
  $out = Join-Path $LOGS "$Name.out.log"
  $err = Join-Path $LOGS "$Name.err.log"
  $process = Start-Process -FilePath $File -ArgumentList $Arguments -WorkingDirectory $WorkDir `
    -RedirectStandardOutput $out -RedirectStandardError $err -PassThru -WindowStyle Hidden
  Write-Host "$Name -> pid $($process.Id)"
  return $process
}

$tools = Join-Path $APP 'tools\demo_session12'
Start-DemoProcess 'replay-backend' $PY @('-B', "$tools\serve_demo_api.py", '--mode', 'replay', '--port', '8791', '--current-projection') $APP | Out-Null
Start-DemoProcess 'paper-backend'  $PY @('-B', "$tools\serve_demo_api.py", '--mode', 'paper',  '--port', '8792', '--keep-state') $APP | Out-Null

$env:VITE_CONFIG_NATIVE_IGNORE_WARNING = 'true'
$env:IMP_E2E_API_PORT = '8791'; $env:IMP_E2E_UI_PORT = '5181'
Start-DemoProcess 'replay-ui' $NODE @("$APP\ui\node_modules\vite\bin\vite.js", '--config', "$tools\vite.demo.config.ts") (Join-Path $APP 'ui') | Out-Null
$env:IMP_E2E_API_PORT = '8792'; $env:IMP_E2E_UI_PORT = '5182'
Start-DemoProcess 'paper-ui' $NODE @("$APP\ui\node_modules\vite\bin\vite.js", '--config', "$tools\vite.demo.config.ts") (Join-Path $APP 'ui') | Out-Null

$deadline = (Get-Date).AddSeconds(90)
while ((Get-Date) -lt $deadline) {
  $ready = @($ports | Where-Object { @(Get-NetTCPConnection -LocalPort $_ -State Listen -ErrorAction SilentlyContinue).Count -gt 0 }).Count
  if ($ready -eq $ports.Count) { break }
  Start-Sleep -Seconds 1
}
foreach ($port in $ports) {
  $count = @(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue).Count
  Write-Host "port $port -> $count listener(s)"
}
Write-Host 'Demo UIs: http://localhost:5181/screener  |  http://localhost:5182/'
Write-Host "Logs: $LOGS"
