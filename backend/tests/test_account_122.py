from contextlib import contextmanager

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.auth_budget import reserve_credential_attempt
from app.core.auth_integration import COOKIE, install_auth
from app.models.auth import AuthSession, AuthUser
from app.models.auth_budget import AuthCredentialBudget
from app.services import auth_service

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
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
        auth_service.create_user(db, "clerk", "Office Clerk", PASSWORD)
    try:
        yield eng
    finally:
        eng.dispose()


@contextmanager
def browser(engine):
    app = FastAPI()

    @app.get("/api/v1/invoices")
    def invoices():
        return {"ok": True}

    install_auth(app, engine)
    with TestClient(
        app, base_url="http://127.0.0.1:5173", client=("127.0.0.1", 12345)
    ) as client:
        yield client


def login(client, username="owner", password=PASSWORD):
    return client.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"username": username, "password": password},
    )


def change(client, csrf, **overrides):
    payload = {
        "username": "newowner",
        "display_name": "New Name",
        "current_password": PASSWORD,
        "new_password": None,
        **overrides,
    }
    return client.post(
        "/api/v1/auth/account", headers={**ORIGIN, "X-PTBiz-CSRF": csrf}, json=payload
    )


def test_rename_preserves_id_revokes_every_session(engine):
    with browser(engine) as a, browser(engine) as b:
        one = login(a).json()
        assert login(b).status_code == 200
        token = a.cookies.get(COOKIE)
        assert change(a, one["csrf"]).status_code == 200
        assert a.get("/api/v1/invoices").status_code == 401
        assert b.get("/api/v1/invoices").status_code == 401
        a.cookies.set(COOKIE, token)
        assert a.get("/api/v1/invoices").status_code == 401
        assert login(a, "owner").status_code == 401
        new = login(a, "newowner").json()
        assert new["id"] == one["id"]
        assert new["display_name"] == "New Name"


def test_password_change_and_other_account_unaffected(engine):
    with browser(engine) as a, browser(engine) as b:
        one = login(a).json()
        assert login(b, "clerk").status_code == 200
        assert (
            change(
                a, one["csrf"], username="owner", new_password="new-secret-password"
            ).status_code
            == 200
        )
        assert login(a).status_code == 401
        assert login(a, password="new-secret-password").status_code == 200
        assert b.get("/api/v1/invoices").status_code == 200


def test_wrong_password_duplicate_and_no_cross_account_update(engine):
    with browser(engine) as a:
        one = login(a).json()
        assert change(a, one["csrf"], current_password="wrong").status_code == 400
        assert change(a, one["csrf"], username="clerk").status_code == 409
        assert change(a, one["csrf"], user_id="arbitrary").status_code == 422
        assert a.get("/api/v1/auth/session").json()["username"] == "owner"
        with Session(engine) as db:
            clerk = db.scalar(select(AuthUser).where(AuthUser.username == "clerk"))
            assert clerk.display_name == "Office Clerk"


def test_csrf_origin_and_anonymous_denied(engine):
    with browser(engine) as a:
        assert change(a, "fake").status_code == 401
        one = login(a).json()
        assert change(a, "fake").status_code == 403
        response = a.post(
            "/api/v1/auth/account",
            headers={"Origin": "https://example.com", "X-PTBiz-CSRF": one["csrf"]},
            json={"username": "newowner"},
        )
        assert response.status_code == 403


def test_no_password_reflection(engine):
    with browser(engine) as a:
        one = login(a).json()
        secret = "private-" + "x" * 130
        result = change(a, one["csrf"], current_password=secret)
        assert result.status_code == 422
        assert secret not in result.text


def test_budget_survives_app_restart(engine):
    with browser(engine) as a:
        for _ in range(10):
            assert login(a, password="wrong").status_code == 401
    with browser(engine) as b:
        assert login(b).status_code == 429


def test_budget_recovers_and_counts_failed_attempts(engine):
    for _ in range(10):
        reserve_credential_attempt(engine, now=1000)
    with pytest.raises(HTTPException) as exc:
        reserve_credential_attempt(engine, now=1059)
    assert exc.value.status_code == 429
    reserve_credential_attempt(engine, now=1060)
    with Session(engine) as db:
        assert db.get(AuthCredentialBudget, 1).attempts == 1


def test_missing_budget_fails_closed(engine):
    with Session(engine) as db, db.begin():
        db.delete(db.get(AuthCredentialBudget, 1))
    with browser(engine) as a:
        assert login(a).status_code == 503


def test_budget_migration_seed_and_rollback():
    import importlib.util
    from pathlib import Path

    from alembic.migration import MigrationContext
    from alembic.operations import Operations
    from sqlalchemy import inspect

    path = (
        Path(__file__).resolve().parents[1]
        / "alembic/versions/e122a0c57002_auth_budget.py"
    )
    spec = importlib.util.spec_from_file_location("budget_migration", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    eng = create_engine("sqlite://")
    try:
        with eng.begin() as conn:
            conn.exec_driver_sql(
                "CREATE TABLE sample_invoices (id INTEGER PRIMARY KEY)"
            )
            conn.exec_driver_sql("INSERT INTO sample_invoices VALUES (1)")
            with Operations.context(MigrationContext.configure(conn)):
                module.upgrade()
                assert (
                    conn.exec_driver_sql(
                        "SELECT attempts FROM auth_credential_budget WHERE id=1"
                    ).scalar()
                    == 0
                )
                module.downgrade()
                assert inspect(conn).get_table_names() == ["sample_invoices"]
                assert (
                    conn.exec_driver_sql("SELECT id FROM sample_invoices").scalar() == 1
                )
    finally:
        eng.dispose()
