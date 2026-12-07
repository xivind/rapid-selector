def test_health_needs_no_password(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_app_from_env_reads_the_environment(env, monkeypatch):
    from app.main import app_from_env

    for name, value in env.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setenv("RAPIDSELECTOR_COMMIT", "3f2a9c1")
    app = app_from_env()
    assert app.state.settings.commit == "3f2a9c1"


def test_utcnow_is_aware():
    from app.clock import utcnow

    assert utcnow().utcoffset().total_seconds() == 0


def test_lifespan_seeds_and_starts_the_checks(settings, clock, openrouter, litellm):
    from fastapi.testclient import TestClient

    from app.main import create_app
    from app.storage.models import CheckRun, Setting

    app = create_app(settings, clock=clock, openrouter=openrouter, litellm=litellm, start_scheduler=True)
    with TestClient(app) as c:
        assert c.get("/health").status_code == 200
        assert Setting.select().count() == 1
        c.portal.call(lambda: __import__("asyncio").gather(*app.state.first_runs))
        assert {r.check for r in CheckRun.select()} == {"status", "prices"}
