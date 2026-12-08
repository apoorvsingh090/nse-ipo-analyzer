"""Hardening checks: health alias, security headers, admin-token guard.

No DB/seed needed: TestClient without context manager does not run the
lifespan bootstrap, and the guarded endpoint must 401 before doing work.
"""
from fastapi.testclient import TestClient


def _client():
    from nse_ipo_analyzer.api.main import app

    return TestClient(app)


def test_health_and_healthz_ok_with_security_headers():
    c = _client()
    for path in ("/health", "/healthz"):
        r = c.get(path)
        assert r.status_code == 200
        assert r.json()["ok"] is True
    assert r.headers.get("x-content-type-options") == "nosniff"
    assert r.headers.get("x-frame-options") == "DENY"


def test_train_guarded_when_admin_token_set(monkeypatch):
    import nse_ipo_analyzer.api.main as main

    monkeypatch.setenv("ADMIN_TOKEN", "test-token-123")
    monkeypatch.setattr(main, "train_from_history", lambda: {"meta": {}, "rep": {}})
    c = _client()
    assert c.post("/models/train").status_code == 401
    assert c.post("/models/train", headers={"X-Admin-Token": "wrong"}).status_code == 401
    r = c.post("/models/train", headers={"X-Admin-Token": "test-token-123"})
    assert r.status_code == 200
