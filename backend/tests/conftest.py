import secrets

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.session import engine, get_db
from app.main import app
from app.models.auth import AuthSession, AuthUser
from app.services import auth_service


@pytest.fixture
def db_session():
    connection = engine.connect()
    transaction = connection.begin()

    session = Session(
        bind=connection,
        autoflush=False,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )

    try:
        yield session
    finally:
        session.close()
        if transaction.is_active:
            transaction.rollback()
        connection.close()


@pytest.fixture(scope="session")
def legacy_auth_session():
    """Create a real authenticated session in a private, in-memory database."""
    auth_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    try:
        AuthUser.__table__.create(auth_engine)
        AuthSession.__table__.create(auth_engine)
        password = secrets.token_urlsafe(32)
        with Session(auth_engine) as db, db.begin():
            auth_service.create_user(db, "legacy-test", "Test User", password)
        with Session(auth_engine) as db, db.begin():
            raw, identity = auth_service.authenticate(db, "legacy-test", password)
        yield auth_engine, raw, identity.csrf
    finally:
        auth_engine.dispose()


@pytest.fixture
def authenticated_client(monkeypatch, legacy_auth_session):
    """Keep the real middleware, but resolve sessions using test-only storage."""
    policy = app.state.ptbiz_auth_policy
    assert not policy.production, "Run legacy tests in local mode only."
    auth_engine, raw, csrf = legacy_auth_session
    resolve = auth_service.resolve

    def resolve_test_session(_db, token, now=None):
        with Session(auth_engine) as db:
            return resolve(db, token, now)

    monkeypatch.setattr(auth_service, "resolve", resolve_test_session)
    with TestClient(
        app,
        base_url="http://127.0.0.1:5173",
        client=("127.0.0.1", 12345),
        headers={
            "Origin": "http://127.0.0.1:5173",
            "X-PTBiz-CSRF": csrf,
        },
        cookies={policy.cookie: raw},
    ) as client:
        yield client


@pytest.fixture
def api_client(db_session, authenticated_client):
    def override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    try:
        yield authenticated_client
    finally:
        app.dependency_overrides.pop(get_db, None)
