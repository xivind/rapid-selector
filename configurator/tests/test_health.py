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
