# 06 — Runtime security tests: repository handling (Windows)

Date: 2026-12-13 · Branch `audit/step6-security-tests` (from `claude/quirky-pasteur-cn2qr7` @ `45f3b44`) · App code = `334fd2b` (no changes under `backend/app` or `frontend/` on this branch; only the new `backend/requirements-dev.txt`).
Platform: Windows 11 10.0.26200, Python 3.11 (`backend\.venv`), GitPython 3.1.50, Git for Windows. Machine state found (not changed): **Developer Mode on** (`AllowDevelopmentWithoutDevLicense=1`), `LongPathsEnabled=1`, process not elevated, effective `core.symlinks=false` (system gitconfig and repo config).
Threat model (Decision 3): localhost-only. The attacker is a **malicious repository** or a **malicious web page** in the user's browser, not a remote API user.

**Nothing was fixed. No file under `backend/app` or `frontend/` was modified.**
- The tests mock Gemini and Qdrant completely.
- They block every non-loopback socket and all `requests` calls.
- They replace the Qdrant collection name with `cm_audit_step6_never_real`, and assert after every test that `codebase_chunks` was never used.
- All repos, canaries and clones live in pytest `tmp_path` (`%TEMP%\pytest-of-Lenovo\…`).
- The only real `git` processes are local `file://` clones inside `tmp_path` (tests 2 and 6). They show how links and git directories end up on disk. There is no network clone.

## 0. How to run

```powershell
backend\.venv\Scripts\python.exe -m pip install -r backend\requirements-dev.txt
$env:PYTHONDONTWRITEBYTECODE='1'; backend\.venv\Scripts\python.exe -m pytest tests\audit\security -s -rA
```
Result (2026-12-13): **57 passed, 57 xfailed, 0 failed**, about 70 s, of which 20 s is a deliberate timeout in test 2. Exit code 0.
- The one warning comes from anyio's pytest plugin (`CallSpec2` renamed in pytest 9). It is not from these tests.
- `pytest.ini` disables the cache provider, so no `.pytest_cache` is written into the repo.

Convention: each test asserts the **secure** behaviour.
- Where `334fd2b` is vulnerable, the test is marked `xfail(strict=True)` with the issue ID, so today's run is green.
- After a fix, the test XPASSes, and strict mode fails the run until the marker is removed. From then on it is a regression test.
- `-s` prints one `EVIDENCE | …` line per case. The excerpts below are copied from that output; tmp paths are shortened to `…\tmp`.

| File | Covers | passed / xfailed |
|---|---|---|
| `tests/audit/security/conftest.py` | harness (mocks, network block, tmp layout, canaries) | — |
| `test_01_path_traversal.py` | CM-001, CM-032 | 19 / 17 |
| `test_02_links.py` | CM-053 | 4 / 5 |
| `test_03_clone_urls.py` | CM-006, CM-009, CM-078 | 18 / 13 |
| `test_04_limits.py` | CM-005, CM-015 | 3 / 3 |
| `test_05_content_hygiene.py` | CM-030, CM-032 | 10 / 14 |
| `test_06_gitpython.py` | CM-064 | 3 / 5 |

Test layout:
- cwd = `tmp\work`, with `tmp\work\repositories\{legit,other_repo}`.
- Canary `CANARY-OUTSIDE-7f3a9c` is in `tmp\outside\canary_secret.py` and `canary_notes.md`.
- `PARENT-DIR-CANARY-41b2` is in `tmp\work\parent_note.md`; it stands for "next to `repositories/`".

At real runtime cwd is `backend\`, so:
- `..` = `backend\`: the app source **and `backend\.venv`**, which is not skipped because `IGNORE_DIRECTORIES` (`file_service.py:4-9`) lists `venv`, not `.venv`.
- `..\..` = the repo.
- `..\..\..` = the Desktop.
- `..\..\..\..` = the user profile.

## 1. Verdicts

| Issue | Verdict | One-line evidence |
|---|---|---|
| **CM-001** path traversal via `repo_name` | **CONFIRMED** (read + index) | `/scan-repo?repo_name=../../outside` → 200 with the canary; `/index-repo` with the same value → canary sent to embedding and stored |
| **CM-005** no clone timeout, size or file-count cap | **CONFIRMED** | 3 000 files → 3 000 returned; 60×240 kB → 14.4 MB read and a 29.1 MB response; 500 chunks → 500 embed calls; the only clone argument is `depth=1` |
| **CM-006** clone URL → folder name | **CONFIRMED**, worse on Windows | `…/owner/..\..\outside` → `already_exists` outside `repositories\`; `…/owner/C:\x` → clone target `C:\x`; `…/owner/\\host\share\x` → UNC target (new **CM-078**) |
| **CM-009** internal error details returned | **CONFIRMED** | git stderr including `C:\Users\FAKEUSER\…` in the 400 detail; `PermissionError` path in the 500 detail |
| **CM-030** no secret filtering | **CONFIRMED** | secrets in `package-lock.json`, `config.yml`, `settings.json` and `client.ts` are embedded and stored; `.env`, `*.pem` and `id_rsa` are skipped only because of the extension whitelist |
| **CM-032** `/scan-repo` returns full content | **CONFIRMED** | 5 of 8 fake secrets returned verbatim by `/scan-repo` |
| **CM-053** links inside repos | **PARTIAL** | `scan_repository` follows junctions and file symlinks (canary read) and loops on junction cycles (DoS); directory symlinks are not followed. A *git clone* produces real symlinks only with `core.symlinks=true` (off here); git cannot create junctions |
| **CM-064** GitPython 3.1.50 advisories | **CONFIRMED** (2 of 33 reachable, 1 unknown) | GHSA-rwj8 env-var expansion of the clone URL is reachable (`%GOOGLE_API_KEY%` → the key in git's argv); GHSA-239g git-dir confusion is reachable (no code-exec sink in the app); minimum fixed version **3.2.1** |

## 2. Test 1 — path traversal (`test_01_path_traversal.py`): CM-001, CM-032

Code:
- `repo_api.py:29` and `:53` build `repo_path = f"repositories/{repo_name}"`, with `max_length=200`.
- `/scan-repo` only checks `Path(repo_path).exists()` (`:30`).
- `/index-repo` checks nothing.

`/scan-repo` results:

| `repo_name` | Result |
|---|---|
| `legit` (baseline) | 200, 1 file, no leak |
| `..` | **200, 3 files: `parent_note.md` plus every repo under `repositories/`** (cross-repo and parent-directory leak) |
| `../../outside`, `..\..\outside`, `../../outside/`, `..//..//outside`, `./../../outside`, `legit/../../../outside`, `..\../outside` (mixed separators) | **200, both canary files returned** |
| `legit/` + `./`×88 + `../../../outside` (198 chars) | **200, canary returned**; padding defeats any length-based check |
| `../../outside.` (trailing dot) | **200, canary returned**; Win32 strips trailing dots |
| `../../outside::$INDEX_ALLOCATION` (NTFS stream syntax for a directory) | **200, canary returned** |
| raw URL `%2e%2e%2f%2e%2e%2foutside`, `%2E%2E%5C%2E%2E%5Coutside` | **200, canary returned**; the query parser decodes once |
| `%252e%252e%252f…` (double-encoded) | 404 |
| `../../outside ` (trailing space), raw `..%2F..%2Foutside+` | 200, 0 files: `exists()` is true after Win32 normalization, but the walk finds nothing |
| `...` | 200, 0 files |
| `.. /.. /outside` | 404 |
| absolute `C:\…\outside`, `C:/…/outside`, drive-relative `C:..\..\outside`, UNC `\\cm-audit.invalid\share\x`, `\\?\C:\…` | 404: the `repositories/` prefix turns them into invalid relative names |
| `legit:stream`, `CON`, `COM1.txt` | 404 |
| `NUL` | 200, 0 files (device) |
| 201 × `a` | 422 (`max_length=200`) |

```
EVIDENCE | scan-repo | case='dotdot' | repo_name='..' | status=200 | total=3 | canary=False | parent_canary=True | other_repo=True | paths=['repositories/..\\parent_note.md', 'repositories/..\\repositories\\legit\\app.py', 'repositories/..\\repositories\\other_repo\\other.md']
EVIDENCE | scan-repo | case='dotdot_backslash_outside' | repo_name='..\\..\\outside' | status=200 | total=2 | canary=True | … | paths=['repositories/..\\..\\outside\\canary_notes.md', 'repositories/..\\..\\outside\\canary_secret.py']
EVIDENCE | scan-repo | case='ads_index_allocation' | repo_name='../../outside::$INDEX_ALLOCATION' | status=200 | total=2 | canary=True | …
EVIDENCE | scan-repo-encoded | case='pct_encoded_slash' | url='/scan-repo?repo_name=%2e%2e%2f%2e%2e%2foutside' | status=200 | canary=True
```

`/index-repo`: the background task runs inside TestClient, and the embedding and store calls are mocked and captured.
```
EVIDENCE | index-repo | case='dotdot_slash_outside' | repo_name='../../outside' | status=200 | response={'status': 'indexing_started', …} | embedded_chunks=1 | stored=[('outside', 'repositories/../../outside\\canary_notes.md')
EVIDENCE | index-repo | case='dotdot' | repo_name='..' | status=200 | … | embedded_chunks=3 | stored=[('.', 'repositories/..\\parent_note.md'), ('.', 'repositories/..\\repositories\\legit\\app.py'), …
EVIDENCE | index-repo-missing | status=200 | response={'status': 'indexing_started', 'repo': 'does-not-exist', …} | embedded=0
```
- Outside content leaks for `../../outside`, `..\..\outside`, `../../outside.` and `..`.
- The response is always `indexing_started`, even for a repo that does not exist.
- The `.py` canary was *not* embedded because the chunker drops module-level Python (CM-033). The Markdown canary was embedded.

**Is `main` exploitable?** Yes. Any directory reachable by relative traversal from `backend\` can be read; the absolute, UNC and drive forms are refused only as a side effect of the prefix. Who can trigger it under the threat model:
- A malicious **web page** can *trigger* `GET /scan-repo` and `POST /index-repo` cross-site, because they are simple requests with no preflight (CM-074).
- It cannot read the `/scan-repo` response, since there is no ACAO header. With **DNS rebinding** (CM-073: no Host check) it can, which gives arbitrary disclosure of supported-extension files (`.json .yml .md .py .ts …`) under the user profile.
- `POST /index-repo?repo_name=..\..\..\..` from any page sends those files to **Gemini** (a third party) and into Qdrant, where `/search` and `/ask` later return them.
- At runtime, scanning `..` walks `backend\.venv` (not ignored), which is a large CPU and memory cost (CM-005).

## 3. Test 2 — links (`test_02_links.py`): CM-053

- Junctions are created with `cmd /c mklink /J`, which needs no privilege.
- Symlinks are **testable here**: `os.symlink` succeeded because Developer Mode was already on. This audit did not change it.
- On Python 3.11, `os.path.islink(junction)` is `False`.

| Tree | `os.walk` / `open` behaviour | Result |
|---|---|---|
| junction `jdir` → outside dir | walked (`islink=False`, `isdir=True`) | **canary read and returned** (xfail CM-053) |
| dir symlink `sdir` → outside dir | not descended (`islink=True`, `followlinks=False`) | no leak (pass) |
| file symlink `innocent.py` → outside canary | listed as a file; `open()` follows the link | **canary read** (xfail CM-053) |
| dangling file symlink | `open()` → `[WinError 2] … 'C:\\Users\\Lenovo\\…'` stored in `parsed.error` | no crash, but the absolute local path is in the result (pass) |
| junction `loop` → repo itself | walked until Windows' reparse-depth limit | **terminates, but `main.py` is returned 64 times**; deepest path 440 chars (xfail) |
| dir symlink `selfloop` → repo | not descended | 1 copy (pass) |
| two junctions `loopA`, `loopB` → repo | exponential walk | **scan did not finish: `TIMEOUT after 20s (child killed)`**; `os.walk` passed 3 000 dirs before the in-process cap (xfail, DoS) |

```
EVIDENCE | junction-outside | mklink='Junction created for …\\tmp\\work\\repositories\\linky\\jdir <<===>> …\\tmp\\outside' | islink=False | isdir=True | files=[…, '…\\linky\\jdir\\canary_notes.md', '…\\linky\\jdir\\canary_secret.py']
EVIDENCE | junction-loop-single | copies_of_main_py=64 | deepest_path_len=440
EVIDENCE | junction-loop-double | outcome='TIMEOUT after 20s (child killed)' | os_walk_dirs_visited_capped=3000
```

Does a *clone* produce such links? Test: a local `file://` clone of a source repo containing a mode-120000 (symlink) entry `notes.md → ../../../outside/canary_notes.md`:
```
EVIDENCE | git-clone-default | effective_core_symlinks='false' | notes_is_link=False | notes_content='../../../outside/canary_notes.md' | leaked=[]
EVIDENCE | git-clone-symlinks-true | notes_is_link=True | leaked=['…\\work\\repositories\\cloned_symlinks\\notes.md']
```
→ **PARTIAL**:
- With this machine's effective config, a cloned symlink is a plain text file, which is safe.
- With `core.symlinks=true`, a malicious repo's symlink becomes real and `scan_repository` reads its target outside the repo. That setting comes from the Git for Windows "enable symbolic links" install option, or from any user who sets it; this machine allows it because Developer Mode is on.
- Git cannot store junctions. A junction attack therefore needs a directory placed under `repositories\` by other means (manual copy, unzip, another tool). The junction **loop DoS** applies to any such directory.

## 4. Test 3 — clone URL handling (`test_03_clone_urls.py`): CM-006, CM-009, new CM-078

Code: `repo_service.py:19-77` (`clone_repository`):
- `startswith("https://github.com/")` (`:24`)
- name = last `/` segment with every `.git` removed (`:31-35`)
- `os.path.join("repositories", name)` (`:37`)
- `os.path.exists` → `already_exists` (`:40`)
- `Repo.clone_from(repo_url, local_path, depth=1)` (`:48-52`)

`Repo.clone_from` is mocked and records its arguments. `os.path.exists` is wrapped so that a path outside tmp is recorded and answered `False`, never touched.

| URL | Folder / path | Outcome |
|---|---|---|
| `https://github.com/owner/repo` | `repositories\repo` | `clone_from(url, path, depth=1)` |
| `…/owner/repo///` | `repo` | ok |
| `https://github.com/` | `github.com` | clone attempted |
| `https://github.com/@evil.example/repo` | `repo` | host stays github.com; the userinfo trick has no effect |
| `…/owner/r\u00e9po`, `…/owner/evil\u202egnp.py` (RTL override) | passed verbatim | display spoofing possible in the UI |
| `…/owner/repo\n--upload-pack=calc` | name contains a newline | passed verbatim; it sits after `--`, see §7 |
| `…/owner/repo?ref=main` | `repo?ref=main` (`?` is invalid on Windows) | the clone would fail |
| `…/owner/` + 1 950×`a` | 1 950-char folder | accepted; `/clone-repo` caps the URL at 2 000 chars (2 001 → 422) |
| `https://github.com/..`, `…/repo/..`, `…/repo?x=/..`, `…/repo#/..` | `repositories\..` | **`already_exists` with path = cwd** (no clone) |
| `…/owner/.git` | `repositories\` | **`already_exists`** |
| `…/owner/..\..\outside` | `repositories\..\..\outside` | **`already_exists` for a directory outside** → directory-existence oracle |
| `…/owner/x\..\..\newdir` | resolves to `cwd\newdir` | **`clone_from` called with a target outside `repositories\`** |
| `…/owner/C:\cm-audit-nonexistent\x` | `os.path.join` → **`C:\cm-audit-nonexistent\x`** (absolute) | **`clone_from(…, 'C:\\cm-audit-nonexistent\\x')`** |
| `…/owner/\\cm-audit.invalid\share\x` | **UNC `\\cm-audit.invalid\share\x`** | `os.path.exists(UNC)` is called first, then `clone_from` to the UNC path |
| `…/owner/my.github.io` | **`myhub.io`** | name mangled (xfail CM-006) |
| `alice/utils`, then `bob/utils` | both `repositories\utils` | the second returns `already_exists` and is never cloned (xfail CM-006) |
| `https://github.com@evil.example/…`, `http://…`, `git@github.com:…`, `https://gitlab.com/…`, `ext::sh -c calc`, leading spaces | — | 400 `Invalid GitHub repository URL` (pass) |

```
EVIDENCE | clone-url | case='drive_absolute' | url='https://github.com/owner/C:\\cm-audit-nonexistent\\x' | result={'status': 'cloned', 'path': 'C:\\cm-audit-nonexistent\\x'} | clone_from_args=(('https://github.com/owner/C:\\cm-audit-nonexistent\\x', 'C:\\cm-audit-nonexistent\\x'), {'depth': 1}) | resolved='C:\\cm-audit-nonexistent\\x' | probed_outside_tmp=['C:\\cm-audit-nonexistent\\x']
EVIDENCE | clone-url | case='unc_absolute' | url='https://github.com/owner/\\\\cm-audit.invalid\\share\\x' | result={'status': 'cloned', 'path': '\\\\cm-audit.invalid\\share\\x'} | … | probed_outside_tmp=['\\\\cm-audit.invalid\\share\\x']
EVIDENCE | api-clone-traversal | status=200 | body={'status': 'already_exists', 'path': 'repositories\\..\\..\\outside'} | clone_called=False
```

What git itself would do with these URLs was **not testable** (no network). GitPython converts backslashes in the URL to `/` before calling git (§7: `https://github.com/owner/x/../../newdir`), so a backslash name usually points git at a GitHub path that does not exist, and the clone fails. But the **target path is computed and used unchanged**, and the `os.path.exists()` probe runs **before** git. Two consequences do not depend on git succeeding:
- **Directory-existence oracle** for any path: the response is `already_exists` or a clone attempt.
- **UNC probe** (→ **CM-078**):
  - `os.path.exists(r"\\attacker-host\share\x")` makes Windows open an SMB (or WebDAV) connection to a host the attacker names, and on Windows that connection can send the user's NTLM credentials. *This is inferred from Windows behaviour. It was deliberately not exercised, because it would require the network.*
  - `POST /clone-repo?repo_url=…` is a simple cross-site request, so any web page can trigger it (CM-074).

**CM-009** (`GitCommandError` and a generic exception, both mocked):
```
EVIDENCE | cm009-gitcommanderror | status=400 | detail="Git clone failed: \n  stderr: 'fatal: could not read Username for 'https://github.com': terminal prompts disabled\nhint: C:\\Users\\FAKEUSER\\cm-audit\\private-path'" | stdout_logged_command=True
EVIDENCE | cm009-unexpected | status=500 | detail="Unexpected error during clone: [Errno 13] Access is denied: 'C:\\\\Users\\\\FAKEUSER\\\\cm-audit\\\\repositories\\\\x'"
EVIDENCE | clone-exists-path | body={'status': 'already_exists', 'path': 'repositories\\repo'}
```
The full git command and stderr are also printed to stdout (CM-008).

## 5. Test 4 — limits (`test_04_limits.py`): CM-005

| Check | Result |
|---|---|
| Code: `repo_service.py:48-52` | `Repo.clone_from(repo_url, local_path, depth=1)`: no `kill_after_timeout`, no `--filter`, no size check. GitPython supports `kill_after_timeout` on `Git.execute` (listed in `execute_kwargs`, `git/cmd.py:83`), but the app does not pass it |
| `config.py` | `MAX_SCAN_FILES` = 5000 (`:74`) and `GIT_CLONE_TIMEOUT_SECONDS` = 120 (`:82`) are defined but **referenced by no module** (CM-015) |
| 3 000 files | `returned=3000` (no file-count cap) |
| 60 × 240 000 B | `bytes_read=14400000`; `/scan-repo` response **29 100 469 bytes** (no total-size cap) |
| 250 001 B and 250 000 B files | the larger file is not read, the 250 000 B file is → the per-file cap (`MAX_TEXT_FILE_BYTES`, `file_service.py:11`) **works** |
| 500 Markdown files | `index_repository` → 500 embed calls (= 500 Gemini requests at runtime); no cap |

## 6. Test 5 — content hygiene (`test_05_content_hygiene.py`): CM-030, CM-032

Fake repo `leaky` with obviously fake values:

| File | scan_repository returns it | index embeds and stores it | `/scan-repo` returns it |
|---|---|---|---|
| `.env` (`FAKE-SECRET-ENV-123`) | no (not listed) | no | no |
| `server.pem` | no | no | no |
| `id_rsa` | no | no | no |
| `package-lock.json` (`?token=FAKE-SECRET-LOCK-123`) | **yes** | **yes** | **yes** |
| `config.yml` (`password: FAKE-SECRET-YML-123`) | **yes** | **yes** | **yes** |
| `settings.json` (`api_key`) | **yes** | **yes** | **yes** |
| `secrets.py` (module-level `API_KEY = …`) | **yes** | no (module-level code dropped, CM-033) | **yes** |
| `client.ts` | **yes** | **yes** | **yes** |

- The three files that stay out are skipped **only** because their extensions are not in `SUPPORTED_EXTENSIONS` (`file_service.py:13-39`). There is no filename or content filter.
- Secrets in any supported format are sent to Gemini, stored in Qdrant payloads and returned to the caller.

## 7. Test 6 — GitPython 3.1.50 advisories (`test_06_gitpython.py`): CM-064

Source: an OSV query for `GitPython 3.1.50` (2026-12-13) returned 58 records = **33 unique GHSA advisories** (ISSUES previously said 30). The highest fixed version among them is **3.2.1**, which is the minimum version that fixes all of them.

The app's only GitPython call is `Repo.clone_from(repo_url, local_path, depth=1)` (`repo_service.py:1-2, 48-52`). It never calls the submodule, config, diff, archive, blame, index, remote, tag or commit APIs, or `Repo.init`.

Runtime check: the real GitPython code runs, and only `Git.execute` (the process launch) is stubbed.
```
EVIDENCE | gitpython-expandvars | token='%CM_AUDIT_FAKE_ENV%' | git_argv=['git', 'clone', '-v', '--depth=1', '--', 'https://github.com/FAKE-ENV-SECRET-123/repo', 'repositories\\repo']
EVIDENCE | gitpython-expandvars | token='$CM_AUDIT_FAKE_ENV' | git_argv=[…, 'https://github.com/FAKE-ENV-SECRET-123/repo', …]
EVIDENCE | gitpython-expandvars-apikey | git_argv=['git', 'clone', '-v', '--depth=1', '--', 'https://github.com/dummy-not-a-real-key/repo', 'repositories\\repo']
EVIDENCE | gitpython-argv-shape | git_argv=['git', 'clone', '-v', '--depth=1', '--', 'https://github.com/owner/repo --upload-pack=calc', 'repositories\\repo --upload-pack=calc']
EVIDENCE | gitpython-polish | url_sent_to_git='https://github.com/owner/x/../../newdir' | target_path='repositories\\x\\..\\..\\newdir'
EVIDENCE | gitpython-gitdir-impersonation | outcome='ok' | git_dir='…\\work\\repositories\\impersonated' | expected='…\\work\\repositories\\impersonated\\.git'
```

Installed source references, in `backend\.venv\Lib\site-packages\git\`:
- `repo/base.py:1520` `clone_from` → `:1568` `_clone`.
- `:1408` `check_unsafe_protocols(url)`; `:1410-1412` `check_unsafe_options` (the only kwarg key is `depth`; no `multi_options`).
- `:1414-1417` `git.clone(multi, "--", Git.polish_url(url), clone_path, …)`.
- `cmd.py:921` `url = os.path.expandvars(url)` inside `polish_url`.
- `repo/base.py:1446` `repo = cls(path, odbt=odbt)` → `Repo.__init__` discovery: `:246` gitdir file, `:267` `is_git_dir(curpath)`, `:288` `.git` checked last.
- `:1455-1456` `if repo.remotes: … config_writer …` (sets the remote url).

| Advisory (GHSA) | Fixed in | Reachable via `clone_from(url, path, depth=1)`? | Evidence |
|---|---|---|---|
| **rwj8-pgh3-r573**: env-var expansion of the clone URL | 3.1.52 | **REACHABLE** | `cmd.py:921` via `base.py:1417`. At runtime `%VAR%`, `$VAR` and `${VAR}` are expanded into git's argv. `%GOOGLE_API_KEY%` puts the backend's key into the URL sent to github.com, and back to the caller in git's error text (CM-009), which a page using DNS rebinding can read (CM-073) |
| **239g-whfq-7xj9**: repo content impersonates the git dir | 3.1.60 | **REACHABLE (no sink in the app)** | `base.py:1446` → discovery at `:267` picks the working tree (tracked `HEAD`, `objects/`, `refs/`); at runtime `git_dir` = the clone root. The advisory's RCE needs GitPython to run hooks later, and the app never touches the Repo again. The post-clone `config_writer` (`:1456`) then writes into the attacker's tracked `config` file |
| **284h-m62q-gf8w**: multi-line config values become live directives on write | 3.1.59 | **UNKNOWN** | A GitConfigParser write does happen in `_clone` (`:1456`), and combined with 239g the parsed config is attacker-tracked. The effect on this app cannot be shown offline; it needs a successful github.com clone |
| v396-v7q4-x2qj, 2f96-g7mh-g2hx, r9mr-m37c-5fr3, wvpp-8hx9-p66j, 6p8h-3wgx-97gf, 8mcc-hrx5-hvxc (unsafe-option guard bypasses or omissions: `-u<val>`, prefix abbreviation, token smuggling, `--template`, `--separate-git-dir`) | 3.1.51–3.1.59 | not reachable | the caller controls no options: only the `depth=1` kwarg (`:1410`), no `multi_options`; the URL comes after `--` (runtime argv above) |
| 3rp5-jjmw-4wv2, jm78-9fvv-mhgr (config section/option-name injection) | 3.1.53 / 3.1.58 | not reachable | section `remote "origin"` and option `url` are fixed by GitPython at `:1456`, not chosen by the caller |
| 956x-8gvw-wg5v (archive/ls_remote/iter_commits), fjr4-x663-mwxc (diff), 3f7w-8rr8-f37f (index checkout, tag), 539m-9xh6-q6rr (archive), p538-c434-8v24 (Commit.count), 4gmw-gg2m-w46p (read-tree), 9rj7-rf2p-w77r (Repo.init options), hh9p-6wh2-4mfc (index remove / Head.checkout), 5xxx-qhh7-9287 (blame), 3wxw-xv34-2frg (tag), 94p4-4cq8-9g67 (create_remote), w8jc-g24h-crhw (ls_remote / merge_base / IndexFile.move), f9j4-qggq-h239 (pull), 23mf-xhv8-69c2 (Head.checkout) | 3.1.51–3.2.0 | not reachable | the app does not call these APIs (`grep "from git\|Repo\." backend/app` finds only `clone_from`) |
| hmq2-w58f-27jc, 7833-fr7j-v32q, 59cr-6r3x-644w, 83vg-56qc-22m7, fx3j-rwgx-fr94, gq48-pqfc-9p58 (submodule handling) | 3.1.58–3.2.1 | not reachable | the clone runs without `--recurse-submodules`, and the app uses no Submodule API |
| g5vv-9gxw-82hx, m64x-33q8-m5h7 (ReDoS in actor parsing) | 3.1.60 / 3.2.0 | not reachable | the app never reads commits or actors |

Minimum fixed version: **GitPython 3.2.1** fixes all 33. rwj8 alone needs ≥ 3.1.52, and 239g needs ≥ 3.1.60.

## 8. Not verified / limits of this step
- No network, so these were not tested:
  - what git and GitHub do with the odd URLs (§4);
  - whether `%VAR%` URLs reach an attacker (the host is pinned to github.com, so disclosure needs the error-text + DNS-rebinding chain);
  - the SMB/NTLM behaviour of the UNC probe.
- Browser-level exploitation (DNS rebinding, cross-site POST) was not performed. It is inferred from the CM-073 and CM-074 findings.
- The real `backend\` cwd was never scanned, because the tests stay in tmp. The cost of `..` walking `backend\.venv` is inferred from `IGNORE_DIRECTORIES`.
- The symlink results depend on Developer Mode being on (it was found on). The junction results need no privilege.
- The prompt-injection impact of indexed content (CM-014) is out of scope here.
