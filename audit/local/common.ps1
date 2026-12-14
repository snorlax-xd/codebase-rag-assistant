# Shared settings for start-all.ps1 / stop-all.ps1 / status.ps1 (dot-sourced).
# Localhost-only, single-user setup. See audit/03c_LOCAL_BASELINE.md.

$RepoRoot    = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$BackendDir  = Join-Path $RepoRoot 'backend'
$FrontendDir = Join-Path $RepoRoot 'frontend\codemind-ai'
$VenvPython  = Join-Path $BackendDir '.venv\Scripts\python.exe'
$QdrantExe   = 'C:\qdrant\qdrant.exe'

$LocalRoot   = 'C:\cm-local'
$LogDir      = Join-Path $LocalRoot 'logs'
$PidDir      = Join-Path $LocalRoot 'pids'
$QdrantData  = Join-Path $LocalRoot 'qdrant'

$BindHost    = '127.0.0.1'
$Services    = @(
    @{ Name = 'qdrant';   Port = 6333; Url = 'http://127.0.0.1:6333/healthz' },
    @{ Name = 'backend';  Port = 8000; Url = 'http://127.0.0.1:8000/' },
    @{ Name = 'frontend'; Port = 3000; Url = 'http://127.0.0.1:3000/' }
)
# Qdrant also opens gRPC on 6334; checked as part of the qdrant service.
$AllPorts    = @(3000, 6333, 6334, 8000)

function Get-PidFile([string]$name) { Join-Path $PidDir "$name.pid" }

# Returns the process recorded in the pid file, only if the same process is
# still running (PID and start time both match), so a recycled PID is never touched.
function Get-OwnedProcess([string]$name) {
    $f = Get-PidFile $name
    if (-not (Test-Path $f)) { return $null }
    $parts = (Get-Content $f -Raw).Trim() -split '\|'
    $procId = [int]$parts[0]
    $p = Get-Process -Id $procId -ErrorAction SilentlyContinue
    if (-not $p) { return $null }
    if ($parts.Count -gt 1) {
        try { if ($p.StartTime.ToString('o') -ne $parts[1]) { return $null } } catch { return $null }
    }
    return $p
}

function Get-Listeners([int[]]$ports) {
    Get-NetTCPConnection -State Listen -ErrorAction SilentlyContinue |
        Where-Object { $ports -contains $_.LocalPort } |
        Sort-Object LocalPort, LocalAddress |
        Select-Object LocalAddress, LocalPort, OwningProcess
}

function Test-Http([string]$url, [string]$method = 'GET', [hashtable]$headers = @{}) {
    try {
        $r = Invoke-WebRequest -Uri $url -Method $method -Headers $headers -UseBasicParsing -TimeoutSec 60 -MaximumRedirection 0 -ErrorAction Stop
        return [int]$r.StatusCode
    } catch {
        if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode }
        return "ERR: $($_.Exception.Message)"
    }
}
