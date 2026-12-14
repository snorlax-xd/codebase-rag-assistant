"""Section A3 - cross-site requests from the user's browser (CM-074).

A page on another site can make the user's browser send requests to localhost:8000.
CORS only hides the response; the request still runs (cost, server-side reads). Since A3:
- any request with `Sec-Fetch-Site: cross-site` is refused (403) unless its Origin is one
  of the app's own origins (127.0.0.1:3000 -> localhost:8000 counts as cross-site);
- any request with a foreign Origin is refused, GET included (browsers that do not send
  Sec-Fetch-Site still send Origin on cross-origin fetches);
- OPTIONS preflights are left to CORSMiddleware.
DNS rebinding is a different attack (the rebinding page is same-origin from the browser's
view): the Host allow-list stops it (test_07).
"""
import pytest

from conftest import evidence

ROUTES = [("GET", "/"), ("GET", "/repo-files?repo_name=legit"), ("GET", "/search?query=x&repo_name=legit"),
          ("GET", "/ask?query=x&repo_name=legit"), ("GET", "/index-status?repo_name=legit"),
          ("GET", "/repo-file?repo_name=legit&path=app.py"), ("GET", "/collection-info"),
          ("POST", "/index-repo?repo_name=legit"), ("POST", "/clone-repo?repo_url=x"),
          ("DELETE", "/delete-collection"), ("HEAD", "/")]


@pytest.mark.parametrize("method,path", ROUTES)
def test_cross_site_requests_are_refused(method, path, ws, client):
    r = client.request(method, path, headers={"Sec-Fetch-Site": "cross-site"})
    evidence("cross-site", method=method, path=path, status=r.status_code)
    assert r.status_code == 403


@pytest.mark.parametrize("method,path", ROUTES)
def test_foreign_origin_is_refused_on_every_method(method, path, ws, client):
    r = client.request(method, path, headers={"Origin": "http://evil.example"})
    assert r.status_code == 403


@pytest.mark.parametrize("site", ["same-origin", "same-site", "none"])
def test_same_site_and_direct_requests_pass(site, ws, client):
    r = client.get("/repo-files", params={"repo_name": "legit"}, headers={"Sec-Fetch-Site": site})
    assert r.status_code == 200


def test_requests_without_fetch_metadata_pass(ws, client):
    """curl, scripts and tests send neither Sec-Fetch-Site nor Origin."""
    assert client.get("/repo-files", params={"repo_name": "legit"}).status_code == 200


def test_cross_site_from_an_allowed_origin_passes(ws, client):
    """UI opened at 127.0.0.1:3000 calling localhost:8000 is cross-site for the browser."""
    r = client.get("/repo-files", params={"repo_name": "legit"},
                   headers={"Sec-Fetch-Site": "cross-site", "Origin": "http://127.0.0.1:3000"})
    assert r.status_code == 200


def test_preflight_is_not_blocked(client):
    r = client.options("/clone-repo", headers={"Origin": "http://localhost:3000", "Sec-Fetch-Site": "cross-site",
                                               "Access-Control-Request-Method": "POST"})
    assert r.status_code == 200 and r.headers.get("access-control-allow-origin") == "http://localhost:3000"


def test_refusal_has_cors_free_plain_body(ws, client):
    r = client.get("/repo-files", params={"repo_name": "legit"}, headers={"Sec-Fetch-Site": "cross-site"})
    assert r.text == "Cross-site request rejected" and "access-control-allow-origin" not in r.headers
