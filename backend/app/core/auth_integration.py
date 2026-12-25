"""A fail-closed local authentication gate for the entire FastAPI app."""

import hmac
import logging
from collections import deque
from threading import BoundedSemaphore, Lock
from time import monotonic

from fastapi import APIRouter, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool
from starlette.responses import JSONResponse

from app.api.v1.endpoints.auth_account import account_router
from app.api.v1.endpoints.user_admin import user_admin_router
from app.core.auth_budget import reserve_credential_attempt
from app.core.auth_policy import load_policy
from app.services import auth_service

COOKIE = "ptbiz_session"
LOGIN_PATH = "/api/v1/auth/login"
LOCAL = {"127.0.0.1", "::1"}
HOSTS = {"localhost:5173", "127.0.0.1:5173", "localhost:8000", "127.0.0.1:8000"}
ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}
SAFE = {"GET", "HEAD", "OPTIONS"}
LOG = logging.getLogger(__name__)


class Login(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class LoginLimit:
    """Bounded process-local throttle for the single-PC development phase."""

    def __init__(self):
        self.lock = Lock()
        self.attempts = deque()
        self.slots = BoundedSemaphore(2)

    def enter(self):
        with self.lock:
            now = monotonic()
            while self.attempts and self.attempts[0] <= now - 60:
                self.attempts.popleft()
            if len(self.attempts) >= 10 or not self.slots.acquire(blocking=False):
                raise HTTPException(
                    429, "Too many login attempts. Try again in one minute."
                )
            self.attempts.append(now)

    def leave(self):
        self.slots.release()


def local_request(request):
    return (
        request.client is not None
        and request.client.host in LOCAL
        and request.headers.get("host", "").lower() in HOSTS
        and not any(
            k == "forwarded" or k.startswith("x-forwarded-") for k in request.headers
        )
    )


def _deny(status, detail):
    return JSONResponse(
        {"detail": detail}, status_code=status, headers={"Cache-Control": "no-store"}
    )


def install_auth(app: FastAPI, engine=None):
    if getattr(app.state, "ptbiz_auth_installed", False):
        raise RuntimeError("PTBiz authentication already registered.")
    if engine is None:
        from app.db.session import engine
    policy = load_policy()
    app.state.ptbiz_auth_policy = policy
    limit = LoginLimit()
    router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])

    def lookup(raw):
        with Session(engine) as db:
            return auth_service.resolve(db, raw)

    @app.middleware("http")
    async def auth_gate(request: Request, call_next):
        # Require the configured local or trusted HTTPS proxy topology.
        if not policy.allowed(request):
            return _deny(403, "Request topology is not permitted.")
        if request.method not in SAFE and not policy.allowed_origin(
            request.headers.get("origin")
        ):
            return _deny(403, "Request origin is not permitted.")
        if request.method == "POST" and request.url.path == LOGIN_PATH:
            if (
                request.headers.get("content-type", "").split(";")[0].strip().lower()
                != "application/json"
            ):
                return _deny(415, "Use application/json.")
        else:
            try:
                identity = await run_in_threadpool(
                    lookup, request.cookies.get(policy.cookie)
                )
            except SQLAlchemyError:
                LOG.error("Authentication database unavailable")
                return _deny(503, "Authentication service unavailable.")
            if identity is None:
                return _deny(401, "Sign in to PTBiz.")
            request.state.ptbiz_identity = identity
            if request.method not in SAFE:
                supplied = request.headers.get("x-ptbiz-csrf", "")
                if not supplied.isascii() or not hmac.compare_digest(
                    supplied, identity.csrf
                ):
                    return _deny(403, "Invalid request verification. Sign in again.")
        response = await call_next(request)
        response.headers["Cache-Control"] = "private, no-store"
        return response

    @router.post("/login")
    async def login(request: Request, response: Response):
        # Read at most 4 KiB; never reflect invalid input including passwords.
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 4096:
                raise HTTPException(413, "Login request too large.")
        try:
            data = Login.model_validate_json(bytes(body))
        except ValidationError as exc:
            raise HTTPException(422, "Invalid login input.") from exc
        raw, identity = await run_in_threadpool(
            check_login, data, request.cookies.get(policy.cookie)
        )
        response.set_cookie(
            policy.cookie,
            raw,
            httponly=True,
            secure=policy.production,
            samesite="strict",
            path="/",
        )
        return identity.payload()

    def check_login(data: Login, previous: str | None):
        limit.enter()
        try:
            reserve_credential_attempt(engine)
            with Session(engine) as db, db.begin():
                result = auth_service.authenticate(db, data.username, data.password)
                if not result:
                    raise HTTPException(401, "Incorrect username or password.")
                raw, identity = result
                auth_service.revoke(db, previous)
        except SQLAlchemyError as exc:
            raise HTTPException(503, "Authentication service unavailable.") from exc
        finally:
            limit.leave()
        return raw, identity

    @router.get("/session")
    def session(request: Request):
        return request.state.ptbiz_identity.payload()

    @router.post("/logout")
    def logout(request: Request, response: Response):
        try:
            with Session(engine) as db, db.begin():
                auth_service.revoke(db, request.cookies.get(policy.cookie))
        except SQLAlchemyError as exc:
            raise HTTPException(503, "Unable to sign out. Try again.") from exc
        response.delete_cookie(
            policy.cookie,
            path="/",
            samesite="strict",
            httponly=True,
            secure=policy.production,
        )
        return {"message": "Signed out"}

    app.include_router(router)
    app.include_router(user_admin_router(engine, limit, policy.cookie))
    app.include_router(
        account_router(engine, limit, policy.cookie, secure=policy.production)
    )
    app.state.ptbiz_auth_installed = True
