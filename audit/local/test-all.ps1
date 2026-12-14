# Every automated check in one run, with a pass/fail summary (Section D3, CM-049).
#
#   powershell -ExecutionPolicy Bypass -File audit\local\test-all.ps1 [-SkipAudits] [-SkipBuild]
#
# Steps: backend tests with line coverage, ruff, mypy, frontend tests with coverage, tsc,
# ESLint, Next.js build, pip-audit (requirements.lock) and npm audit. The two audits ask the
# package registries about known vulnerabilities (network); -SkipAudits leaves them out.
# Reports go to C:\cm-local\reports (outside the repository). Exit code 0 only if every
# step passed. Needs: backend\.venv (requirements + requirements-dev), the tools venv
# C:\cm-local\tools\venv (ruff, mypy, pip-audit; see audit-deps.ps1), and npm ci done.
param(
    [switch]$SkipAudits,
    [switch]$SkipBuild
)

$ErrorActionPreference = 'Continue'
$Root     = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Backend  = Join-Path $Root 'backend'
$Frontend = Join-Path $Root 'frontend\codemind-ai'
$AppPy    = Join-Path $Backend '.venv\Scripts\python.exe'
$Tools    = 'C:\cm-local\tools\venv\Scripts'
$Reports  = 'C:\cm-local\reports'
New-Item -ItemType Directory -Force $Reports | Out-Null

$results = New-Object System.Collections.ArrayList

function Invoke-Step([string]$Name, [string]$Dir, [string]$Log, [scriptblock]$Command, [string]$Pattern = '') {
    Write-Host ("== {0}" -f $Name)
    $start = Get-Date
    Push-Location $Dir
    try {
        $output = & $Command 2>&1 | ForEach-Object { "$_" }
        $code = $LASTEXITCODE
    } finally {
        Pop-Location
    }
    $logPath = Join-Path $Reports $Log
    [System.IO.File]::WriteAllLines($logPath, [string[]]$output, (New-Object System.Text.UTF8Encoding($false)))
    $note = ''
    if ($Pattern) {
        $hit = $output | Select-String -Pattern $Pattern | Select-Object -Last 1
        if ($hit) { $note = $hit.Line.Trim() }
    }
    $ok = ($code -eq 0)
    [void]$results.Add([pscustomobject]@{
        Step = $Name; Result = $(if ($ok) { 'PASS' } else { 'FAIL' })
        Seconds = [int]((Get-Date) - $start).TotalSeconds; Detail = $note
    })
    if (-not $ok) { Write-Host ("   failed (exit {0}); log: {1}" -f $code, $logPath) -ForegroundColor Red }
}

if (-not (Test-Path $AppPy)) { Write-Error "Backend venv missing: $AppPy"; exit 2 }

Invoke-Step 'backend tests + coverage' $Root 'backend-tests.log' {
    & $AppPy (Join-Path $PSScriptRoot 'pycoverage.py') (Join-Path $Reports 'backend-coverage.md') -q -p no:cacheprovider
} 'passed|failed|backend coverage'

Invoke-Step 'ruff' $Backend 'ruff.log' { & "$Tools\ruff.exe" check app } 'All checks passed|Found'
Invoke-Step 'mypy' $Backend 'mypy.log' { & "$Tools\mypy.exe" --python-executable $AppPy app } 'Success|Found'

Invoke-Step 'frontend tests + coverage' $Frontend 'frontend-tests.log' {
    node --test --experimental-test-coverage --test-coverage-include='src/**' 'tests/**/*.test.mjs'
} '^. (pass|fail) |all files'
Invoke-Step 'tsc --noEmit' $Frontend 'tsc.log' { npx tsc --noEmit -p . }
Invoke-Step 'eslint' $Frontend 'lint.log' { npm run lint --silent } 'problems'
if (-not $SkipBuild) {
    Invoke-Step 'next build' $Frontend 'build.log' { npm run build --silent } 'Compiled'
}

if (-not $SkipAudits) {
    Invoke-Step 'pip-audit (requirements.lock)' $Backend 'pip-audit.log' {
        & "$Tools\pip-audit.exe" -r requirements.lock --require-hashes --disable-pip --no-deps --progress-spinner off
    } 'No known vulnerabilities|Found'
    Invoke-Step 'npm audit' $Frontend 'npm-audit.log' { npm audit } 'found|vulnerabilit'
}

Write-Host ''
$results | Format-Table -AutoSize Step, Result, Seconds, Detail | Out-String -Width 200 | Write-Host
$failed = @($results | Where-Object { $_.Result -eq 'FAIL' }).Count
if ($failed -eq 0) {
    Write-Host ("ALL {0} STEPS PASSED  (reports: {1})" -f $results.Count, $Reports) -ForegroundColor Green
    exit 0
}
Write-Host ("{0} OF {1} STEPS FAILED  (reports: {2})" -f $failed, $results.Count, $Reports) -ForegroundColor Red
exit 1
