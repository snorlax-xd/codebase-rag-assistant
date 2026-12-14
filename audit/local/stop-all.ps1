# Stop only the processes start-all.ps1 started (pid files in C:\cm-local\pids).
# A pid is only killed if the recorded start time still matches (no recycled PIDs).
# Usage:  powershell -ExecutionPolicy Bypass -File audit\local\stop-all.ps1

. (Join-Path $PSScriptRoot 'common.ps1')

foreach ($name in 'frontend', 'backend', 'qdrant') {
    $f = Get-PidFile $name
    if (-not (Test-Path $f)) { Write-Host ("{0,-8} no pid file" -f $name); continue }
    $p = Get-OwnedProcess $name
    if ($p) {
        # /T: also stop children (next dev workers; the venv python launcher's child interpreter).
        & taskkill.exe /PID $p.Id /T /F 2>&1 | Out-Null
        Start-Sleep -Milliseconds 500
        $still = Get-Process -Id $p.Id -ErrorAction SilentlyContinue
        if ($still) { Write-Host ("{0,-8} pid {1} STILL RUNNING" -f $name, $p.Id) -ForegroundColor Red; continue }
        Write-Host ("{0,-8} stopped pid {1}" -f $name, $p.Id)
    } else {
        Write-Host ("{0,-8} not running (stale pid file)" -f $name)
    }
    Remove-Item $f -Force
}

$left = Get-Listeners $AllPorts
if ($left) {
    Write-Host 'Still listening (not stopped by this script):' -ForegroundColor Yellow
    $left | Format-Table -AutoSize | Out-String | Write-Host
} else {
    Write-Host "Ports $($AllPorts -join ', ') are free."
}
