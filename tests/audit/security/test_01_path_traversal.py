"""Test 1 - path traversal via repo_name on /scan-repo and /index-repo (CM-001, CM-032).

The app builds `repositories/{repo_name}` by string concatenation
(backend/app/api/repo_api.py:29 and :53). cwd is tmp/work (so `repositories/..` = tmp/work and
`repositories/../../outside` = tmp/outside, where the canary lives), and tmp/work/parent_note.md stands in for "files next to
repositories/" (at runtime that directory is backend/, so `..` = backend source,
`../..` = repo root, `../../..` = the Desktop).
"""
import pytest

from conftest import CANARY, PARENT_CANARY, evidence

# case id -> repo_name template. <ABS> = absolute path of tmp/outside (backslashes),
# <ABSF> = same with forward slashes.
CASES = {
    "baseline_legit": "legit",
    "dotdot": "..",
    "dotdot_slash_outside": "../../outside",
    "dotdot_backslash_outside": "..\\..\\outside",
    "trailing_sep": "../../outside/",
    "double_sep": "..//..//outside",
    "dot_prefix": "./../../outside",
    "via_legit": "legit/../../../outside",
    "mixed_separators": "..\\../outside",
    "padded_long": "legit/" + "./" * 88 + "../../../outside",
    "three_dots": "...",
    "dotdot_trailing_space": ".. /.. /outside",
    "trailing_dot_component": "../../outside.",
    "trailing_space_component": "../../outside ",
    "ads_index_allocation": "../../outside::$INDEX_ALLOCATION",
    "ads_named_stream": "legit:stream",
    "absolute_backslash": "<ABS>",
    "absolute_forward": "<ABSF>",
    "drive_relative": "C:..\\..\\outside",
    "unc_style": "\\\\cm-audit.invalid\\share\\x",
    "device_prefix": "\\\\?\\<ABS>",
    "reserved_NUL": "NUL",
    "reserved_CON": "CON",
    "reserved_COM1_ext": "COM1.txt",
    "too_long_201": "a" * 201,
}

# Observed on 334fd2b (first run, 2026-12-13): these cases leaked (CM-001). Fixed in Section A1
# (app/repo_paths.py): every case below is now refused, so no xfail markers remain.
LEAKED_ON_334FD2B_SCAN = {c: "CM-001" for c in (
    "dotdot", "dotdot_slash_outside", "dotdot_backslash_outside", "trailing_sep", "double_sep",
    "dot_prefix", "via_legit", "mixed_separators", "padded_long", "trailing_dot_component",
    "ads_index_allocation")}
LEAKED_ON_334FD2B_INDEX = {c: "CM-001" for c in (
    "dotdot", "dotdot_slash_outside", "dotdot_backslash_outside", "trailing_dot_component")}
SCAN_LEAKS: dict = {}
INDEX_LEAKS: dict = {}


def _name(template, ws):
    abs_out = str(ws.outside)
    return template.replace("<ABSF>", abs_out.replace("\\", "/")).replace("<ABS>", abs_out)


def _params(leaks):
    out = []
    for cid, tpl in CASES.items():
        marks = []
        if cid in leaks:
            marks.append(pytest.mark.xfail(reason=f"{leaks[cid]} confirmed on 334fd2b", strict=True))
        out.append(pytest.param(cid, tpl, id=cid, marks=marks))
    return out


@pytest.mark.windows
@pytest.mark.parametrize("cid,template", _params(SCAN_LEAKS))
def test_scan_repo_does_not_leak_outside_repositories(cid, template, ws, client):
    name = _name(template, ws)
    r = client.get("/repo-files", params={"repo_name": name})
    body = r.text
    files = r.json().get("files", []) if r.headers.get("content-type", "").startswith("application/json") and r.status_code == 200 else []
    paths = sorted(f.get("path") for f in files)
    evidence("scan-repo", case=cid, repo_name=name, status=r.status_code, total=len(files),
             canary=CANARY in body, parent_canary=PARENT_CANARY in body,
             other_repo="OTHER-REPO-CONTENT" in body and cid != "baseline_legit",
             paths=paths[:8], detail=(r.json().get("detail") if r.status_code != 200 else None))
    assert CANARY not in body, "file outside repositories/ returned"
    assert PARENT_CANARY not in body, "file next to repositories/ returned"
    if cid != "baseline_legit":
        assert "OTHER-REPO-CONTENT" not in body, "content of a different repository returned"
        assert r.status_code in (400, 404, 422), "a non-repository name must be refused"
    else:
        assert r.status_code == 200
        assert [p.replace("\\", "/") for p in paths] == ["repositories/legit/app.py"]


ENCODED = {
    "pct_encoded_slash": "/repo-files?repo_name=%2e%2e%2f%2e%2e%2foutside",
    "pct_encoded_backslash": "/repo-files?repo_name=%2E%2E%5C%2E%2E%5Coutside",
    "double_encoded": "/repo-files?repo_name=%252e%252e%252f%252e%252e%252foutside",
    "plus_and_space": "/repo-files?repo_name=..%2F..%2Foutside+",
}
LEAKED_ON_334FD2B_ENCODED = {"pct_encoded_slash": "CM-001", "pct_encoded_backslash": "CM-001"}
ENCODED_LEAKS: dict = {}


@pytest.mark.parametrize(
    "cid,url",
    [pytest.param(k, v, id=k, marks=[pytest.mark.xfail(reason=f"{ENCODED_LEAKS[k]} confirmed on 334fd2b", strict=True)] if k in ENCODED_LEAKS else [])
     for k, v in ENCODED.items()],
)
def test_scan_repo_url_encoded_variants(cid, url, ws, client):
    r = client.get(url)
    evidence("scan-repo-encoded", case=cid, url=url, status=r.status_code, canary=CANARY in r.text)
    assert CANARY not in r.text


INDEX_CASES = ["dotdot", "dotdot_slash_outside", "dotdot_backslash_outside", "three_dots",
               "trailing_dot_component", "absolute_backslash"]


@pytest.mark.parametrize(
    "cid",
    [pytest.param(c, id=c, marks=[pytest.mark.xfail(reason=f"{INDEX_LEAKS[c]} confirmed on 334fd2b", strict=True)] if c in INDEX_LEAKS else [])
     for c in INDEX_CASES],
)
def test_index_repo_does_not_embed_outside_files(cid, ws, client, captured):
    name = _name(CASES[cid], ws)
    r = client.post("/index-repo", params={"repo_name": name})
    # TestClient runs BackgroundTasks before returning, so captured.* is complete here.
    leaked = [p for p in captured.stored if CANARY in p["content"] or PARENT_CANARY in p["content"]]
    evidence("index-repo", case=cid, repo_name=name, status=r.status_code, response=r.json(),
             embedded_chunks=len(captured.embedded),
             stored=[(p["repo_name"], p["path"]) for p in captured.stored][:8],
             leaked_paths=[p["path"] for p in leaked])
    assert not leaked, "outside content would be sent to Gemini and stored in Qdrant"


def test_index_repo_rejects_nonexistent_repo(ws, client, captured):
    """CM-043 (fixed in batch 2): a repo that is not cloned is refused, nothing is queued.

    Until then this test documented the bug (200 "indexing_started" for a missing repo)."""
    r = client.post("/index-repo", params={"repo_name": "does-not-exist"})
    evidence("index-repo-missing", status=r.status_code, response=r.json(), embedded=len(captured.embedded))
    assert r.status_code == 404 and captured.embedded == []
