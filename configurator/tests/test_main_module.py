import runpy


def test_python_m_app_runs_uvicorn_with_our_log_format(monkeypatch):
    calls = []
    monkeypatch.setattr("uvicorn.run", lambda *a, **kw: calls.append((a, kw)))
    runpy.run_module("app", run_name="__main__")
    (args, kw), = calls
    assert args == ("app.main:app_from_env",)
    assert kw["factory"] is True and (kw["host"], kw["port"]) == ("0.0.0.0", 8000)
    assert kw["log_config"]["formatters"]["default"]["()"].__name__ == "UTCFormatter"
    assert kw["proxy_headers"] is False
