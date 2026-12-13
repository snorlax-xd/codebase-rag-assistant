# Start Qdrant, backend and frontend bound to 127.0.0.1 only.
# Usage:  powershell -ExecutionPolicy Bypass -File audit\local\start-all.ps1
# Real Gemini key (optional): set $env:CM_REAL_KEY in the shell first. It is passed
# only to the backend process environment and is never printed or written to disk.

$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'common.ps1')

foreach ($d in $LocalRoot, $LogDir, $PidDir, $QdrantData) { New-Item -ItemType Directory -Force $d | Out-Null }

# Refuse to start if something we did not start already holds a port.
$busy = Get-Listeners $AllPorts
if ($busy) {
    Write-Host 'Ports already in use - not starting anything:' -ForegroundColor Red
    $busy | Format-Table -AutoSize | Out-String | Write-Host
    Write-Host 'If these are ours, run stop-all.ps1 first.'
    exit 1
}
foreach ($req in $QdrantExe, $VenvPython, (Join-Path $FrontendDir 'node_modules\next\dist\bin\next')) {
    if (-not (Test-Path $req)) { Write-Host "Missing: $req" -ForegroundColor Red; exit 1 }
}

# Run a process with temporary environment variables; restore the caller's env afterwards.
function Start-Owned([string]$name, [string]$exe, [string[]]$argList, [string]$workDir, [hashtable]$envVars) {
    $saved = @{}
    foreach ($k in $envVars.Keys) {
        $saved[$k] = [Environment]::GetEnvironmentVariable($k, 'Process')
        [Environment]::SetEnvironmentVariable($k, $envVars[$k], 'Process')
    }
    try {
        $sp = @{
            FilePath               = $exe
            WorkingDirectory       = $workDir
            RedirectStandardOutput = (Join-Path $LogDir "$name.out.log")
            RedirectStandardError  = (Join-Path $LogDir "$name.err.log")
            WindowStyle            = 'Hidden'
            PassThru               = $true
        }
        if ($argList.Count -gt 0) { $sp.ArgumentList = $argList }   # PS 5.1 rejects an empty ArgumentList
        $p = Start-Process @sp
    } finally {
        foreach ($k in $envVars.Keys) { [Environment]::SetEnvironmentVariable($k, $saved[$k], 'Process') }
    }
    "$($p.Id)|$($p.StartTime.ToString('o'))" | Set-Content -Path (Get-PidFile $name) -Encoding ascii
    Write-Host ("started {0,-8} pid {1}" -f $name, $p.Id)
}

function Wait-Port([int]$port, [int]$seconds) {
    $deadline = (Get-Date).AddSeconds($seconds)
    while ((Get-Date) -lt $deadline) {
        if (Get-Listeners @($port)) { return $true }
        Start-Sleep -Milliseconds 500
    }
    return $false
}

# 1. Qdrant
Start-Owned 'qdrant' $QdrantExe @() $QdrantData @{
    'QDRANT__SERVICE__HOST'          = $BindHost
    'QDRANT__STORAGE__STORAGE_PATH'  = (Join-Path $QdrantData 'storage')
    'QDRANT__STORAGE__SNAPSHOTS_PATH'= (Join-Path $QdrantData 'snapshots')
    'QDRANT__TELEMETRY_DISABLED'     = 'true'
}
if (-not (Wait-Port 6333 60)) { Write-Host 'qdrant did not open 6333 within 60s - see logs' -ForegroundColor Red; exit 1 }

# 2. Backend
$key = if ($env:CM_REAL_KEY) { $env:CM_REAL_KEY } else { 'dummy-not-a-real-key' }
$keyKind = if ($env:CM_REAL_KEY) { 'real key from CM_REAL_KEY' } else { 'dummy key' }
Start-Owned 'backend' $VenvPython @('-m','uvicorn','app.main:app','--host',$BindHost,'--port','8000') $BackendDir @{
    'GOOGLE_API_KEY' = $key
    'QDRANT_HOST'    = 'localhost'
    'QDRANT_PORT'    = '6333'
    'PYTHONUNBUFFERED' = '1'
}
Remove-Variable key
Write-Host "backend GOOGLE_API_KEY: $keyKind"
if (-not (Wait-Port 8000 90)) { Write-Host 'backend did not open 8000 within 90s - see logs' -ForegroundColor Red; exit 1 }

# 3. Frontend (next dev)
$node = (Get-Command node -ErrorAction Stop).Source
Start-Owned 'frontend' $node @('node_modules\next\dist\bin\next','dev','-H',$BindHost,'-p','3000') $FrontendDir @{
    'NEXT_PUBLIC_API_URL'     = 'http://localhost:8000'
    'NEXT_TELEMETRY_DISABLED' = '1'
}
if (-not (Wait-Port 3000 120)) { Write-Host 'frontend did not open 3000 within 120s - see logs' -ForegroundColor Red; exit 1 }

Write-Host ''
Write-Host 'All started. Open http://localhost:3000   (logs: C:\cm-local\logs)'
Write-Host 'Status: audit\local\status.ps1    Stop: audit\local\stop-all.ps1'
