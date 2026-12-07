import time

import pytest
from fastapi import APIRouter, Depends

from app.auth import require_bearer

PASSWORD = "test-password-not-real"


def login(client, password=PASSWORD):
    return client.post("/login", data={"username": "rapid-selector", "password": password}, follow_redirects=False)


def test_login_page_as_the_mockup(client):
    html = client.get("/login").text
    assert '<input type="text" name="username" value="rapid-selector" autocomplete="username" hidden>' in html
    assert 'autocomplete="current-password"' in html and ">Log in</button>" in html
    assert "Wrong password." not in html
    assert "CONFIGURATOR_PASSWORD" not in html and ".env" not in html  # no note under the button


def test_login_sets_the_cookie_and_goes_to_the_page(client):
    r = login(client)
    assert r.status_code == 303 and r.headers["location"] == "/"
    cookie = r.headers["set-cookie"].lower()
    assert cookie.startswith("rapidselector_session=") and "httponly" in cookie and "samesite=strict" in cookie
    assert "max-age=43200" in cookie
    assert client.get("/", follow_redirects=False).status_code == 200


def test_wrong_password_waits_and_says_so(client, monkeypatch):
    waited = []

    async def sleep(seconds):
        waited.append(seconds)

    monkeypatch.setattr("app.auth.asyncio.sleep", sleep)
    r = login(client, "nope")
    assert r.status_code == 401 and "Wrong password." in r.text and waited == [1]
    assert "set-cookie" not in r.headers


def test_no_session_redirects_to_login(client):
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"


def test_htmx_without_a_session_gets_hx_redirect(client):  # Review Focus 5
    r = client.get("/", headers={"HX-Request": "true"}, follow_redirects=False)
    assert r.status_code == 200 and r.headers["hx-redirect"] == "/login"


def test_a_cookie_older_than_12_hours_is_refused(client, monkeypatch):
    login(client)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 12 * 3600 + 5)
    assert client.get("/", follow_redirects=False).status_code == 303


def test_each_request_renews_the_cookie(client, monkeypatch):
    login(client)
    real = time.time
    monkeypatch.setattr(time, "time", lambda: real() + 11 * 3600)
    r = client.get("/", follow_redirects=False)
    assert r.status_code == 200 and "rapidselector_session=" in r.headers["set-cookie"]
    monkeypatch.setattr(time, "time", lambda: real() + 22 * 3600)  # 11 h after the renewal
    assert client.get("/", follow_redirects=False).status_code == 200


def test_logout_clears(client):
    login(client)
    r = client.post("/logout", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/login"
    assert client.get("/", follow_redirects=False).status_code == 303


@pytest.fixture
def api_client(client):
    router = APIRouter(prefix="/api", dependencies=[Depends(require_bearer)])
    router.add_api_route("/probe", lambda: {"ok": True})
    client.app.include_router(router)
    return client


def test_api_needs_the_bearer_even_with_a_cookie(api_client):
    login(api_client)
    r = api_client.get("/api/probe")
    assert r.status_code == 401 and r.json() == {"error": "Wrong or missing password."}
    assert api_client.get("/api/probe", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_api_bearer_works(api_client):
    r = api_client.get("/api/probe", headers={"Authorization": f"Bearer {PASSWORD}"})
    assert r.status_code == 200 and r.json() == {"ok": True}


def test_health_and_metrics_are_open(client):
    assert client.get("/health").status_code == 200
    assert client.get("/metrics").status_code == 404  # off, but not a login redirect
