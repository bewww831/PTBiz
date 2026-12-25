from contextlib import contextmanager

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.auth_integration import COOKIE, install_auth
from app.core.auth_security import hash_password, verify_password
from app.models.auth import AuthSession, AuthUser
from app.models.auth_budget import AuthCredentialBudget
from app.services import auth_service

ORIGIN = {"Origin": "http://127.0.0.1:5173"}


@pytest.fixture
def engine(monkeypatch):
    # Keep request tests fast; the real scrypt KDF is independently tested below.
    monkeypatch.setattr(auth_service, "hash_password", lambda p: "hash:" + p)
    monkeypatch.setattr(auth_service, "verify_password", lambda p, s: s == "hash:" + p)
    eng = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    AuthUser.__table__.create(eng)
    AuthSession.__table__.create(eng)
    AuthCredentialBudget.__table__.create(eng)
    with Session(eng) as budget_db, budget_db.begin():
        budget_db.add(AuthCredentialBudget(id=1, window_started=0, attempts=0))
    with Session(eng) as db, db.begin():
        auth_service.create_user(db, "owner", "Owner", "a-long-password")
    try:
        yield eng
    finally:
        eng.dispose()


@contextmanager
def client(engine, host="127.0.0.1"):
    app = FastAPI()

    @app.get("/api/v1/invoices")
    def invoices():
        return {"invoices": ["protected"]}

    @app.post("/api/v1/invoices")
    def create():
        return {"saved": True}

    install_auth(app, engine)
    with TestClient(
        app, base_url="http://127.0.0.1:5173", client=(host, 12345)
    ) as browser:
        yield browser


def sign_in(browser, password="a-long-password", origin=ORIGIN):
    return browser.post(
        "/api/v1/auth/login",
        headers=origin,
        json={"username": "owner", "password": password},
    )


def test_real_password_hash():
    first = hash_password("a-long-password")
    second = hash_password("a-long-password")
    assert first != second
    assert "a-long-password" not in first
    assert verify_password("a-long-password", first)
    assert not verify_password("bad", first)
    assert not verify_password("bad", "broken")


def test_unauthenticated_all_routes(engine):
    with client(engine) as browser:
        for path in (
            "/api/v1/invoices",
            "/api/v1/auth/session",
            "/docs",
            "/openapi.json",
        ):
            assert browser.get(path).status_code == 401


def test_login_csrf_and_logout(engine):
    with client(engine) as browser:
        login = sign_in(browser)
        assert login.status_code == 200
        assert "httponly" in login.headers["set-cookie"].lower()
        assert "samesite=strict" in login.headers["set-cookie"].lower()
        assert "password" not in login.text
        csrf = login.json()["csrf"]
        token = browser.cookies.get(COOKIE)
        with Session(engine) as db:
            record = db.scalar(select(AuthSession))
            assert record.token_digest != token
        assert browser.get("/api/v1/invoices").status_code == 200
        assert browser.post("/api/v1/invoices", headers=ORIGIN).status_code == 403
        assert (
            browser.post(
                "/api/v1/invoices", headers={**ORIGIN, "X-PTBiz-CSRF": csrf}
            ).status_code
            == 200
        )
        assert (
            browser.post(
                "/api/v1/invoices",
                headers={"Origin": "https://hostile.example", "X-PTBiz-CSRF": csrf},
            ).status_code
            == 403
        )
        assert (
            browser.post(
                "/api/v1/auth/logout", headers={**ORIGIN, "X-PTBiz-CSRF": csrf}
            ).status_code
            == 200
        )
        browser.cookies.set(COOKIE, token)
        assert browser.get("/api/v1/invoices").status_code == 401


def test_invalid_password_and_login_origin(engine):
    with client(engine) as browser:
        assert sign_in(browser, "wrong").status_code == 401
        assert sign_in(browser, origin={}).status_code == 403
        assert (
            sign_in(browser, origin={"Origin": "https://bad.example"}).status_code
            == 403
        )
        assert browser.get("/api/v1/invoices").status_code == 401


def test_reset_revokes_and_disable_blocks(engine):
    with client(engine) as browser:
        assert sign_in(browser).status_code == 200
        with Session(engine) as db, db.begin():
            auth_service.reset_password(db, "owner", "new-long-password")
        assert browser.get("/api/v1/invoices").status_code == 401
        assert sign_in(browser, "new-long-password").status_code == 200
        with Session(engine) as db, db.begin():
            auth_service.set_active(db, "owner", False)
        assert browser.get("/api/v1/invoices").status_code == 401
        assert sign_in(browser, "new-long-password").status_code == 401


def test_expiration(engine):
    with Session(engine) as db, db.begin():
        raw, _ = auth_service.authenticate(db, "owner", "a-long-password", now=100)
        assert auth_service.resolve(db, raw, now=101)
        assert (
            auth_service.resolve(db, raw, now=100 + auth_service.SESSION_SECONDS)
            is None
        )


def test_remote_and_forwarded_denied(engine):
    with client(engine, host="192.168.1.2") as browser:
        assert sign_in(browser).status_code == 403
    with client(engine) as browser:
        assert (
            browser.post(
                "/api/v1/auth/login",
                headers={**ORIGIN, "X-Forwarded-For": "127.0.0.1"},
                json={"username": "owner", "password": "a-long-password"},
            ).status_code
            == 403
        )


def test_throttle(engine):
    with client(engine) as browser:
        for _ in range(10):
            assert sign_in(browser, "wrong").status_code == 401
        assert sign_in(browser).status_code == 429


def test_invalid_login_never_reflects_password(engine):
    with client(engine) as browser:
        secret = "private-" + "x" * 130
        response = sign_in(browser, secret)
        assert response.status_code == 422
        assert secret not in response.text


def test_migration_only_creates_auth_tables():
    import importlib.util
    from pathlib import Path

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect

    path = (
        Path(__file__).resolve().parents[1]
        / "alembic/versions"
        / "e121a0c57001_auth_accounts.py"
    )
    spec = importlib.util.spec_from_file_location("auth_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    eng = create_engine("sqlite://")
    try:
        with eng.begin() as conn:
            conn.exec_driver_sql(
                "CREATE TABLE example_invoice (id INTEGER PRIMARY KEY)"
            )
            conn.exec_driver_sql("INSERT INTO example_invoice VALUES (1)")
            with Operations.context(MigrationContext.configure(conn)):
                module.upgrade()
                assert set(inspect(conn).get_table_names()) == {
                    "example_invoice",
                    "auth_users",
                    "auth_sessions",
                }
                assert (
                    conn.exec_driver_sql("SELECT id FROM example_invoice").scalar() == 1
                )
                module.downgrade()
                assert inspect(conn).get_table_names() == ["example_invoice"]
                assert (
                    conn.exec_driver_sql("SELECT id FROM example_invoice").scalar() == 1
                )
    finally:
        eng.dispose()
