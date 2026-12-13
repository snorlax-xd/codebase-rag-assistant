# Live smoke test of the local stack (Section B, after each dependency group).
# Starts the stack, creates a one-file fixture repo, checks the main endpoints and the
# backend log, removes the fixture and stops the stack. Dummy Gemini key unless
# CM_REAL_KEY is set (then /search may return 200 instead of 502).
$ErrorActionPreference = 'Continue'
$Root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
$Fixture = Join-Path $Root 'backend\repositories\smoke__repo'
New-Item -ItemType Directory -Force $Fixture | Out-Null
[IO.File]::WriteAllText((Join-Path $Fixture 'main.py'), "import os`n`ndef run():`n    return 1`n")
& (Join-Path $PSScriptRoot 'start-all.ps1') | Select-Object -Last 1
$checks = [ordered]@{
    '/'                                           = '200'
    '/collection-info'                            = '200'
    '/repo-files?repo_name=smoke__repo'           = '200'
    '/repo-file?repo_name=smoke__repo&path=main.py' = '200'
    '/search?query=x&repo_name=smoke__repo'       = '502'
}
$fail = 0
foreach ($u in $checks.Keys) {
    $code = curl.exe -s -o NUL -w "%{http_code}" "http://127.0.0.1:8000$u"
    $ok = if ($code -eq $checks[$u]) { 'ok' } else { $fail++; 'UNEXPECTED' }
    "{0,-50} {1} (expected {2}) {3}" -f $u, $code, $checks[$u], $ok
}
$q = curl.exe -s -o NUL -w "%{http_code}" "http://127.0.0.1:6333/collections"
"{0,-50} {1} (expected 401) {2}" -f 'qdrant /collections without key', $q, $(if ($q -eq '401') { 'ok' } else { $fail++; 'UNEXPECTED' })
$fe = curl.exe -s -o NUL -w "%{http_code}" "http://127.0.0.1:3000/"
"{0,-50} {1} (expected 200) {2}" -f 'frontend /', $fe, $(if ($fe -eq '200') { 'ok' } else { $fail++; 'UNEXPECTED' })
$errs = (Get-Content (Join-Path 'C:\cm-local\logs' 'backend.err.log') -Encoding UTF8 -ErrorAction SilentlyContinue | Select-String 'Traceback|ImportError|ModuleNotFoundError|Logging error' | Measure-Object).Count
"backend log errors: $errs"; if ($errs) { $fail++ }
& (Join-Path $PSScriptRoot 'stop-all.ps1') | Select-Object -Last 1
Remove-Item -Recurse -Force $Fixture -Confirm:$false
if ($fail) { Write-Host "SMOKE: $fail problem(s)" -ForegroundColor Red; exit 1 } else { Write-Host 'SMOKE: all ok' }
