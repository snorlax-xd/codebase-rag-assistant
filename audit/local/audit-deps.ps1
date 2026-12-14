# Repeatable dependency audit for CodeMind (Section B, audit/FIX_RULES.md).
#
# Runs pip-audit (requirements.txt and the installed backend venv), pip check, pip list,
# pipdeptree, npm audit and npm ls; saves the raw outputs to -OutDir and prints a
# summary table (advisory counts by package / severity).
#
# Usage (from the repo root):
#   .\audit\local\audit-deps.ps1                      # writes audit\deps\after
#   .\audit\local\audit-deps.ps1 -OutDir audit\deps\before
#
# Audit tools live in their own venv under C:\cm-local\tools (never in the app venv).
# Create it once with:
#   uv venv --python 3.11 C:\cm-local\tools\venv
#   uv pip install --python C:\cm-local\tools\venv\Scripts\python.exe pip-audit pipdeptree
#
# Outputs contain no secrets; the local repo path is replaced with <repo>.

param(
    [string]$OutDir = "audit\deps\after"
)

$ErrorActionPreference = "Continue"
$Root     = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$ToolsPy  = "C:\cm-local\tools\venv\Scripts\python.exe"
$ToolsDir = "C:\cm-local\tools\venv\Scripts"
$AppPy    = Join-Path $Root "backend\.venv\Scripts\python.exe"
$Frontend = Join-Path $Root "frontend\codemind-ai"
$Out      = Join-Path $Root $OutDir
$env:UV_CACHE_DIR = "C:\cm-local\uv-cache"

if (-not (Test-Path $ToolsPy)) { Write-Error "Tools venv missing: $ToolsPy (see the header of this script)"; exit 2 }
if (-not (Test-Path $AppPy))   { Write-Error "Backend venv missing: $AppPy"; exit 2 }
New-Item -ItemType Directory -Force $Out | Out-Null

function Save-Output([string]$Name, [scriptblock]$Command) {
    $path = Join-Path $Out $Name
    $text = & $Command 2>&1 | Out-String
    $text = $text.Replace($Root, "<repo>")
    Set-Content -Path $path -Value $text -Encoding utf8
}

Write-Host "== Python ($AppPy)"
Save-Output "pip-version.txt"    { & $AppPy -m pip --version }
Save-Output "pip-list.txt"       { & $AppPy -m pip list }
Save-Output "pip-freeze-all.txt" { & $AppPy -m pip freeze --all }
Save-Output "pip-check.txt"      { & $AppPy -m pip check; "pip check exit $LASTEXITCODE" }
Save-Output "pipdeptree.txt"     { & "$ToolsDir\pipdeptree.exe" --python $AppPy }

Write-Host "== pip-audit (requirements.txt; resolves in a temporary environment)"
$req = Join-Path $Root "backend\requirements.txt"
Save-Output "pip-audit-requirements.log" {
    & "$ToolsDir\pip-audit.exe" -r $req -f json -o (Join-Path $Out "pip-audit-requirements.json"); "exit $LASTEXITCODE"
}
Write-Host "== pip-audit (installed venv, exact versions incl. pip/setuptools)"
Save-Output "pip-audit-venv.log" {
    & "$ToolsDir\pip-audit.exe" -r (Join-Path $Out "pip-freeze-all.txt") --no-deps --disable-pip -f json -o (Join-Path $Out "pip-audit-venv.json"); "exit $LASTEXITCODE"
}

Write-Host "== npm ($Frontend)"
Push-Location $Frontend
try {
    Save-Output "node-npm-version.txt" { node -v; npm -v }
    $npmAudit = npm audit --json 2>$null | Out-String
    Set-Content -Path (Join-Path $Out "npm-audit.json") -Value $npmAudit -Encoding utf8
    Save-Output "npm-ls.txt" { npm ls --depth=0 }
} finally { Pop-Location }

Write-Host ""
& $ToolsPy (Join-Path $PSScriptRoot "deps_summary.py") $Out
