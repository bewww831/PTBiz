import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.core.auth_integration import install_auth
from app.models.auth import AuthSession, AuthUser
from app.models.auth_budget import AuthCredentialBudget
from app.services import auth_service, user_admin_service

ORIGIN = {"Origin": "http://127.0.0.1:5173"}
PASSWORD = "test-owner-password"
STAFF = "test-staff-password"


@pytest.fixture
def world(monkeypatch):
    monkeypatch.setenv("PTBIZ_AUTH_MODE", "local")
    monkeypatch.setattr(auth_service, "hash_password", lambda p: "hash:" + p)
    monkeypatch.setattr(auth_service, "verify_password", lambda p, s: s == "hash:" + p)
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    for model in (AuthUser, AuthSession, AuthCredentialBudget):
        model.__table__.create(engine)
    with Session(engine) as db, db.begin():
        db.add(AuthCredentialBudget(id=1, window_started=0, attempts=0))
        auth_service.create_user(db, "owner", "Owner", PASSWORD)
        auth_service.create_user(db, "staff", "Staff", STAFF)
        db.flush()
        user_admin_service.grant_owner(db, "owner")
    app = FastAPI()
    install_auth(app, engine)
    try:
        with TestClient(
            app, base_url="http://127.0.0.1:5173", client=("127.0.0.1", 12345)
        ) as browser:
            yield browser, engine
    finally:
        engine.dispose()


def login(browser, username, password):
    result = browser.post(
        "/api/v1/auth/login",
        headers=ORIGIN,
        json={"username": username, "password": password},
    )
    assert result.status_code == 200
    return {**ORIGIN, "X-PTBiz-CSRF": result.json()["csrf"]}


def payload():
    return {
        "username": "newstaff",
        "display_name": "New staff",
        "password": STAFF,
        "owner_password": PASSWORD,
    }


def test_anonymous_and_staff_denied(world):
    browser, _ = world
    assert browser.get("/api/v1/auth/users").status_code == 401
    headers = login(browser, "staff", STAFF)
    assert browser.get("/api/v1/auth/users/access").json() == {"is_owner": False}
    assert browser.get("/api/v1/auth/users").status_code == 403
    assert (
        browser.post("/api/v1/auth/users", json=payload(), headers=headers).status_code
        == 403
    )


def test_owner_create_csrf_and_no_role_injection(world):
    browser, _ = world
    headers = login(browser, "owner", PASSWORD)
    assert browser.get("/api/v1/auth/users/access").json() == {"is_owner": True}
    assert (
        browser.post("/api/v1/auth/users", json=payload(), headers=ORIGIN).status_code
        == 403
    )
    tampered = {**payload(), "is_owner": True}
    assert (
        browser.post("/api/v1/auth/users", json=tampered, headers=headers).status_code
        == 422
    )
    wrong = {**payload(), "owner_password": "wrong"}
    assert (
        browser.post("/api/v1/auth/users", json=wrong, headers=headers).status_code
        == 400
    )
    created = browser.post("/api/v1/auth/users", json=payload(), headers=headers)
    assert created.status_code == 201
    assert created.json()["is_owner"] is False
    assert "password" not in created.text
    duplicate = browser.post("/api/v1/auth/users", json=payload(), headers=headers)
    assert duplicate.status_code == 422
    assert all(
        "password_hash" not in user for user in browser.get("/api/v1/auth/users").json()
    )


def test_edit_disables_revokes_and_protects_owner(world):
    browser, engine = world
    login(browser, "staff", STAFF)
    staff_cookie = browser.cookies.get("ptbiz_session")
    # Simulate a second browser logging in rather than revoking the staff cookie.
    browser.cookies.clear()
    headers = login(browser, "owner", PASSWORD)
    users = browser.get("/api/v1/auth/users").json()
    owner = next(x for x in users if x["is_owner"])
    staff = next(x for x in users if not x["is_owner"])
    data = {
        "username": "staff2",
        "display_name": "Staff Two",
        "new_password": "replacement-password",
        "is_active": False,
        "owner_password": PASSWORD,
    }
    response = browser.patch(
        "/api/v1/auth/users/" + owner["id"], json=data, headers=headers
    )
    assert response.status_code == 403
    response = browser.patch(
        "/api/v1/auth/users/" + staff["id"], json=data, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["is_active"] is False
    with Session(engine) as db:
        assert auth_service.resolve(db, staff_cookie) is None
        assert (
            db.scalar(select(AuthUser).where(AuthUser.id == staff["id"])).username
            == "staff2"
        )
    data["is_active"] = True
    data["new_password"] = None
    assert (
        browser.patch(
            "/api/v1/auth/users/" + staff["id"], json=data, headers=headers
        ).status_code
        == 200
    )
    login(browser, "staff2", "replacement-password")
