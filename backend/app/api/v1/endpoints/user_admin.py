"""Owner authorization is enforced server-side for each operation."""

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.core.auth_budget import reserve_credential_attempt
from app.services import user_admin_service as service


class CreateStaff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    password: str = Field(min_length=12, max_length=128)
    owner_password: str = Field(min_length=1, max_length=128)


class EditStaff(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=3, max_length=64)
    display_name: str = Field(min_length=1, max_length=120)
    is_active: bool
    new_password: str | None = Field(default=None, min_length=12, max_length=128)
    owner_password: str = Field(min_length=1, max_length=128)


async def parse(request, model):
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != (
        "application/json"
    ):
        raise HTTPException(415, "Use application/json.")
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > 4096:
            raise HTTPException(413, "Request too large.")
        body.extend(chunk)
    try:
        return model.model_validate_json(bytes(body))
    except ValidationError as exc:
        raise HTTPException(422, "Invalid user details.") from exc


def user_admin_router(engine, limit, cookie):
    router = APIRouter(prefix="/api/v1/auth/users", tags=["user management"])

    def identity(request):
        user = getattr(request.state, "ptbiz_identity", None)
        if user is None:
            raise HTTPException(401, "Sign in to PTBiz.")
        return request.cookies.get(cookie), user.id

    def execute(operation, raw, uid, *args, write=False):
        entered = False
        try:
            if write:
                # Reject staff before consuming the shared credential budget.
                with Session(engine) as db:
                    service.require_owner(db, raw, uid)
                limit.enter()
                entered = True
                reserve_credential_attempt(engine)
            with Session(engine) as db, db.begin():
                return operation(db, raw, uid, *args)
        except service.SessionEnded as exc:
            raise HTTPException(401, "Sign in again.") from exc
        except service.Forbidden as exc:
            raise HTTPException(403, "Owner access required.") from exc
        except service.NotFound as exc:
            raise HTTPException(404, "Account not found.") from exc
        except service.WrongPassword as exc:
            raise HTTPException(400, "Owner password is incorrect.") from exc
        except IntegrityError as exc:
            raise HTTPException(409, "Username is already in use.") from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
        except SQLAlchemyError as exc:
            raise HTTPException(503, "User management unavailable.") from exc
        finally:
            if entered:
                limit.leave()

    @router.get("/access")
    def access(request: Request):
        return execute(
            lambda db, raw, uid: {"is_owner": service.actor(db, raw, uid).is_owner},
            *identity(request),
        )

    @router.get("")
    def list_accounts(request: Request):
        return execute(service.list_users, *identity(request))

    @router.post("", status_code=201)
    async def create(request: Request):
        data = await parse(request, CreateStaff)
        return await run_in_threadpool(
            execute, service.create_staff, *identity(request), data, write=True
        )

    @router.patch("/{user_id}")
    async def edit(user_id: str, request: Request):
        data = await parse(request, EditStaff)
        return await run_in_threadpool(
            execute, service.edit_staff, *identity(request), user_id, data, write=True
        )

    return router
