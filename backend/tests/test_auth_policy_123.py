import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.auth_integration import install_auth
from app.core.auth_policy import load_policy
from app.models.auth import AuthSession, AuthUser
from app.models.auth_budget import AuthCredentialBudget
from app.services import auth_service

PASSWORD = "original-password"


@pytest.fixture
def engine(monkeypatch):
    monkeypatch.setattr(auth_service, "hash_password", lambda p: "hash:" + p)
    monkeypatch.setattr(auth_service, "verify_password", lambda p, s: s == "hash:" + p)
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for table in (
        AuthUser.__table__,
        AuthSession.__table__,
        AuthCredentialBudget.__table__,
    ):
        table.create(eng)
    with Session(eng) as db, db.begin():
        db.add(AuthCredentialBudget(id=1, window_started=0, attempts=0))
        auth_service.create_user(db, "owner", "Owner", PASSWORD)
    try:
        yield eng
    finally:
        eng.dispose()


ORIGIN = "https://ptbiz.example.test"
SECRET = "x" * 43
HEADERS = {"X-PTBiz-Proxy-Secret": SECRET, "X-Forwarded-Proto": "https"}


@pytest.fixture
def production(monkeypatch):
    monkeypatch.setenv("PTBIZ_AUTH_MODE", "production")
    monkeypatch.setenv("PTBIZ_PUBLIC_ORIGIN", ORIGIN)
    monkeypatch.setenv("PTBIZ_PROXY_SECRET", SECRET)


@pytest.mark.parametrize("origin", ["http://example.test", ORIGIN + "/", "https://a"])
def test_reject_insecure_config(production, monkeypatch, origin):
    monkeypatch.setenv("PTBIZ_PUBLIC_ORIGIN", origin)
    with pytest.raises(RuntimeError):
        load_policy()


def test_missing_secret(production, monkeypatch):
    monkeypatch.delenv("PTBIZ_PROXY_SECRET")
    with pytest.raises(RuntimeError):
        load_policy()


def test_production_login_and_logout(production, engine):
    app = FastAPI()
    install_auth(app, engine)
    with TestClient(
        app, base_url=ORIGIN, client=("127.0.0.1", 12345), headers=HEADERS
    ) as c:
        path = "/api/v1/auth"
        assert c.get(path + "/session").status_code == 401
        for headers in [
            {"X-PTBiz-Proxy-Secret": "wrong"},
            {"X-Forwarded-Proto": "http"},
            {"Host": "wrong.example.test"},
        ]:
            assert c.get(path + "/session", headers=headers).status_code == 403
        credentials = {"username": "owner", "password": PASSWORD}
        assert c.post(path + "/login", json=credentials).status_code == 403
        response = c.post(path + "/login", json=credentials, headers={"Origin": ORIGIN})
        assert response.status_code == 200
        cookie = response.headers["set-cookie"]
        assert "__Host-ptbiz_session=" in cookie
        assert all(
            x in cookie.lower() for x in ["secure", "httponly", "samesite=strict"]
        )
        assert c.get(path + "/session").status_code == 200
        assert c.post(path + "/logout", headers={"Origin": ORIGIN}).status_code == 403
        response = c.post(
            path + "/logout",
            headers={"Origin": ORIGIN, "X-PTBiz-CSRF": response.json()["csrf"]},
        )
        assert response.status_code == 200
        assert "Secure" in response.headers["set-cookie"]
        assert c.get(path + "/session").status_code == 401
    with TestClient(
        app, base_url=ORIGIN, client=("203.0.113.1", 12345), headers=HEADERS
    ) as c:
        assert c.get("/api/v1/auth/session").status_code == 403


def test_local_rejects_proxy_headers(monkeypatch, engine):
    monkeypatch.setenv("PTBIZ_AUTH_MODE", "local")
    app = FastAPI()
    install_auth(app, engine)
    with TestClient(
        app, base_url="http://127.0.0.1:8000", client=("127.0.0.1", 12345)
    ) as c:
        assert c.get("/api/v1/auth/session", headers=HEADERS).status_code == 403
        assert c.get("/api/v1/auth/session").status_code == 401
