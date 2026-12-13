# Live adversarial pass against the local CodeMind backend (Section A, audit/FIX_RULES.md).
#
# Needs the stack running (audit\local\start-all.ps1). Sends hostile requests with curl and
# prints one line per probe: id, HTTP status, time, and a short verdict. Never prints keys.
#
# Fixtures are created under backend\repositories and removed at the end:
#   cm-adv-loop   one file + a directory junction pointing at itself (junction loop)
#   cm-adv-big    more files than MAX_SCAN_FILES (default 5000)
#   cm-adv-ok     one small file (control)
# Junctions are removed with `rmdir` (removes the link, never the target).
#
# Usage: .\audit\local\adversarial.ps1 [-Out audit\adversarial-after.txt] [-BigFiles 5200]

param(
    [string]$Out = "",
    [int]$BigFiles = 5200,
    [string]$Api = "http://127.0.0.1:8000"
)

$ErrorActionPreference = "Continue"
$Root  = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path
$Repos = Join-Path $Root "backend\repositories"
New-Item -ItemType Directory -Force $Repos | Out-Null
$lines = New-Object System.Collections.Generic.List[string]

function Write-Line([string]$s) { $lines.Add($s); Write-Host $s }

function New-Fixtures {
    $ok = Join-Path $Repos "cm-adv-ok"; New-Item -ItemType Directory -Force $ok | Out-Null
    Set-Content -Encoding utf8 (Join-Path $ok "main.py") "def ok():`n    return 1`n"
    Set-Content -Encoding utf8 (Join-Path $ok ".env") "TOKEN=CM-ADV-FAKE-SECRET-123`n"
    $loop = Join-Path $Repos "cm-adv-loop"; New-Item -ItemType Directory -Force $loop | Out-Null
    Set-Content -Encoding utf8 (Join-Path $loop "main.py") "def loop():`n    return 1`n"
    if (-not (Test-Path (Join-Path $loop "self"))) { cmd /c mklink /J "$loop\self" "$loop" | Out-Null }
    $big = Join-Path $Repos "cm-adv-big"
    if (-not (Test-Path $big)) {
        New-Item -ItemType Directory -Force $big | Out-Null
        1..$BigFiles | ForEach-Object { [System.IO.File]::WriteAllText((Join-Path $big ("f{0:D5}.md" -f $_)), "x$_`n") }
    }
}

function Remove-Fixtures {
    $loop = Join-Path $Repos "cm-adv-loop"
    if (Test-Path "$loop\self") { cmd /c rmdir "$loop\self" | Out-Null }   # link only
    foreach ($n in "cm-adv-loop", "cm-adv-ok", "cm-adv-big") {
        $p = Join-Path $Repos $n
        if (Test-Path $p) { Remove-Item -Recurse -Force $p -Confirm:$false }
    }
}

# Probe: id, method, path (already URL-encoded), extra headers; prints status, seconds, body excerpt.
function Invoke-Probe([string]$Id, [string]$Method, [string]$PathQuery, [string[]]$Headers = @(), [int]$MaxTime = 60) {
    Remove-Item "$env:TEMP\cm-adv-body.txt" -ErrorAction SilentlyContinue
    $cargs = @("-s", "-o", "$env:TEMP\cm-adv-body.txt", "-w", "%{http_code} %{time_total}", "-X", $Method, "--max-time", "$MaxTime")
    foreach ($h in $Headers) { $cargs += @("-H", $h) }
    $cargs += "$Api$PathQuery"
    $res = (& curl.exe @cargs) -split " "
    $body = if (Test-Path "$env:TEMP\cm-adv-body.txt") { Get-Content "$env:TEMP\cm-adv-body.txt" -Raw -Encoding UTF8 } else { "" }
    if ($null -eq $body) { $body = "" }
    $files = ([regex]::Matches($body, '"file_name"')).Count
    $excerpt = ($body -replace '\s+', ' ')
    if ($excerpt.Length -gt 110) { $excerpt = $excerpt.Substring(0, 110) + "..." }
    $excerpt = $excerpt.Replace($Root, "<repo>").Replace($Root.Replace('\', '\\'), "<repo>")
    Write-Line ("{0,-34} {1,-4} {2,6}s files={3,-5} {4}" -f $Id, $res[0], $res[1], $files, $excerpt)
}

New-Fixtures
Write-Line ("== adversarial pass {0:yyyy-MM-ddTHH:mm:ss} against {1}" -f (Get-Date), $Api)

# 1. Host / Origin / Sec-Fetch-Site
Invoke-Probe "host-evil"                 GET  "/" @("Host: evil.example")
Invoke-Probe "origin-evil-post-clone"    POST "/clone-repo?repo_url=https://github.com/owner/repo" @("Origin: http://evil.example")
Invoke-Probe "cross-site-get-list"       GET  "/repo-files?repo_name=cm-adv-ok" @("Origin: http://evil.example", "Sec-Fetch-Site: cross-site")
Invoke-Probe "cross-site-get-search"     GET  "/search?query=x&repo_name=cm-adv-ok" @("Sec-Fetch-Site: cross-site")
Invoke-Probe "same-origin-get-list"      GET  "/repo-files?repo_name=cm-adv-ok" @("Origin: http://localhost:3000", "Sec-Fetch-Site: same-site")
Invoke-Probe "docs"                      GET  "/docs"
Invoke-Probe "openapi"                   GET  "/openapi.json"

# 2. Traversal and Windows path strings (repo_name)
$names = [ordered]@{
    "dotdot"        = "..";                     "dotdot2"       = "..%2F..";
    "dotdot-bslash" = "..%5C..";                "drive"         = "C%3A%5CWindows";
    "drive-rel"     = "C%3A..%5C..";            "unc"           = "%5C%5Ccm-audit.invalid%5Cshare";
    "device"        = "%5C%5C%3F%5CC%3A%5C";     "reserved-nul"  = "NUL";
    "reserved-com1" = "COM1.txt";               "ads"           = "cm-adv-ok%3A%3A%24INDEX_ALLOCATION";
    "trailing-dot"  = "cm-adv-ok.";             "trailing-space"= "cm-adv-ok%20";
    "long-201"      = ("a" * 201)
}
foreach ($k in $names.Keys) { Invoke-Probe ("list-" + $k) GET ("/repo-files?repo_name=" + $names[$k]) }
Invoke-Probe "index-dotdot"              POST "/index-repo?repo_name=.."
Invoke-Probe "status-dotdot"             GET  "/index-status?repo_name=.."

# 2b. One-file endpoint (/repo-file, after A2): traversal, drive, junction, sensitive file
$filePaths = [ordered]@{
    "file-ok"          = "main.py";
    "file-dotdot"      = "..%2Fcm-adv-loop%2Fmain.py";
    "file-dotdot-bs"   = "..%5C..%5Capp%5Cmain.py";
    "file-drive"       = "C%3A%5CWindows%5Cwin.ini";
    "file-unc"         = "%5C%5Chost%5Cshare%5Cx";
    "file-ads"         = "main.py%3A%3A%24DATA";
    "file-env"         = ".env"
}
foreach ($k in $filePaths.Keys) { Invoke-Probe $k GET ("/repo-file?repo_name=cm-adv-ok&path=" + $filePaths[$k]) }
Invoke-Probe "file-junction"             GET  "/repo-file?repo_name=cm-adv-loop&path=self%2Fmain.py"

# 3. Links and size
Invoke-Probe "list-junction-loop"        GET  "/repo-files?repo_name=cm-adv-loop" @() 90
Invoke-Probe "list-oversized"            GET  "/repo-files?repo_name=cm-adv-big" @() 90

# 4. Clone URL strings (rejected before git runs after A1; skipped before A1 to avoid real clones)
if ($env:CM_ADV_CLONE -eq "1") {
    foreach ($u in @("https://github.com/owner/%25GOOGLE_API_KEY%25", "https://github.com/owner/..%5C..%5Cx",
                     "https://github.com/owner/C%3A%5Cx", "https://github.com/owner/%5C%5Chost%5Cshare%5Cx",
                     "https://github.com%40evil.example/owner/repo", "http://github.com/owner/repo")) {
        Invoke-Probe ("clone " + $u.Substring(19)) POST ("/clone-repo?repo_url=" + $u)
    }
} else { Write-Line "clone probes skipped (set CM_ADV_CLONE=1 once URLs are validated before git runs)" }

Remove-Fixtures
if ($Out) { $lines | Set-Content -Encoding utf8 (Join-Path $Root $Out); Write-Host "saved $Out" }
