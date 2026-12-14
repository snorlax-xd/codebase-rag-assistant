# Show which of our processes are running, what listens on our ports, and a quick HTTP check.
# Usage:  powershell -ExecutionPolicy Bypass -File audit\local\status.ps1

. (Join-Path $PSScriptRoot 'common.ps1')

Write-Host '== Processes (from pid files)'
foreach ($s in $Services) {
    $p = Get-OwnedProcess $s.Name
    $state = if ($p) { "running pid $($p.Id)" } elseif (Test-Path (Get-PidFile $s.Name)) { 'NOT running (stale pid file)' } else { 'not started' }
    Write-Host ("  {0,-8} {1}" -f $s.Name, $state)
}

Write-Host '== Listeners'
$l = Get-Listeners $AllPorts
if ($l) {
    foreach ($row in $l) {
        $flag = if ($row.LocalAddress -eq '127.0.0.1') { 'ok (loopback)' } else { 'WARNING: not loopback-only' }
        Write-Host ("  {0,-15} {1,-5} pid {2,-6} {3}" -f $row.LocalAddress, $row.LocalPort, $row.OwningProcess, $flag)
    }
} else { Write-Host '  none' }

Write-Host '== HTTP'
foreach ($s in $Services) { Write-Host ("  {0,-8} {1} -> {2}" -f $s.Name, $s.Url, (Test-Http $s.Url)) }
