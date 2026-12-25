"""Authenticated self-service account settings."""

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth_budget import reserve_credential_attempt
from app.services import auth_account_service


class AccountUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str | None = Field(default=None, min_length=12, max_length=128)


def account_router(engine, limit, cookie: str, *, secure=False):
    router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])

    def save(data: AccountUpdate, raw_session: str | None, user_id: str):
        limit.enter()
        try:
            reserve_credential_attempt(engine)
            with Session(engine) as db, db.begin():
                return auth_account_service.update_account(
                    db, raw_session=raw_session, user_id=user_id, **data.model_dump()
                )
        except auth_account_service.SessionEnded as exc:
            raise HTTPException(401, "Sign in again.") from exc
        except auth_account_service.WrongPassword as exc:
            raise HTTPException(400, "Current password is incorrect.") from exc
        except (auth_account_service.UsernameTaken, IntegrityError) as exc:
            raise HTTPException(409, "Username is already in use.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except SQLAlchemyError as exc:
            raise HTTPException(503, "Account settings unavailable.") from exc
        finally:
            limit.leave()

    @router.post("/account")
    async def change_account(request: Request, response: Response):
        # The existing global middleware enforces session, origin and CSRF.
        identity = getattr(request.state, "ptbiz_identity", None)
        if identity is None:
            raise HTTPException(401, "Sign in to PTBiz.")
        if (
            request.headers.get("content-type", "").split(";")[0].strip().lower()
            != "application/json"
        ):
            raise HTTPException(415, "Use application/json.")
        body = bytearray()
        async for chunk in request.stream():
            if len(body) + len(chunk) > 4096:
                raise HTTPException(413, "Account request too large.")
            body.extend(chunk)
        try:
            data = AccountUpdate.model_validate_json(bytes(body))
        except ValidationError as exc:
            raise HTTPException(422, "Invalid account details.") from exc
        username = await run_in_threadpool(
            save, data, request.cookies.get(cookie), identity.id
        )
        response.delete_cookie(
            cookie, path="/", samesite="strict", httponly=True, secure=secure
        )
        return {"username": username, "message": "Account updated. Sign in again."}

    return router
