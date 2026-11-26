# Stop only the isolated Session 12 demo processes. No production service is touched.
$ports = @(8791, 8792, 5181, 5182)
foreach ($port in $ports) {
  $listeners = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue
  foreach ($listener in $listeners) {
    Write-Host "stopping demo listener on $port (pid $($listener.OwningProcess))"
    Stop-Process -Id $listener.OwningProcess -Force -ErrorAction SilentlyContinue
  }
}
Start-Sleep -Milliseconds 800
foreach ($port in $ports) {
  Write-Host "port $port -> $(@(Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue).Count) listener(s)"
}
