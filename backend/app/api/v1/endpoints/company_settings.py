"""Opt-in local development management endpoints. Do not enable in cloud yet."""

import os

from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from app.core.company_identity import CompanyIdentity
from app.services import company_settings_service as service

router = APIRouter(prefix="/company-settings", tags=["company-settings"])
LOCAL = {"127.0.0.1", "::1", "localhost"}
ORIGINS = {"http://localhost:5173", "http://127.0.0.1:5173"}


class CompanyUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    company: CompanyIdentity
    expected_revision: str = Field(min_length=1, max_length=64)


class LogoUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    data: str = Field(min_length=4, max_length=service.MAX_ENCODED)


def require_local(request: Request):
    app = request.scope.get("app")
    policy = getattr(getattr(app, "state", None), "ptbiz_auth_policy", None)
    if policy is not None and policy.production:
        if (
            os.getenv("PTBIZ_ENABLE_COMPANY_SETTINGS") != "1"
            or not policy.allowed(request)
            or getattr(request.state, "ptbiz_identity", None) is None
        ):
            raise HTTPException(403, "Company settings unavailable.")
        return
    # No authentication exists yet. Explicitly disabled by default and only
    # intended for a directly connected local dev server, never a reverse proxy.
    if os.getenv("PTBIZ_ENABLE_LOCAL_SETTINGS") != "1":
        raise HTTPException(
            403, "Local settings are disabled. Enable only on your dev PC."
        )
    origin = request.headers.get("origin")
    host = request.url.hostname
    if (
        request.client is None
        or request.client.host not in LOCAL
        or host not in LOCAL
        or (origin is not None and origin not in ORIGINS)
        or any(
            k.lower() == "forwarded" or k.lower().startswith("x-forwarded-")
            for k in request.headers
        )
    ):
        raise HTTPException(403, "Settings are restricted to the local development PC.")


def _call(fn, *args):
    try:
        return fn(*args)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    except OSError as exc:
        raise HTTPException(503, "Unable to read or save company assets.") from exc


@router.get("")
def read_settings(request: Request, response: Response):
    require_local(request)
    response.headers["Cache-Control"] = "private, no-store"
    return _call(service.get_settings)


@router.put("")
def update_settings(data: CompanyUpdate, request: Request, response: Response):
    require_local(request)
    response.headers["Cache-Control"] = "private, no-store"
    return _call(service.save_company, data.company, data.expected_revision)


@router.get("/logo")
def logo(request: Request):
    require_local(request)
    raw = _call(service.read_logo)
    if raw is None:
        raise HTTPException(404, "No company logo configured")
    return Response(
        raw, media_type="image/png", headers={"Cache-Control": "private, no-store"}
    )


@router.put("/logo")
def upload_logo(data: LogoUpdate, request: Request, response: Response):
    require_local(request)
    response.headers["Cache-Control"] = "private, no-store"
    return _call(service.save_logo, data.data)


@router.delete("/logo")
def delete_logo(request: Request, response: Response):
    require_local(request)
    response.headers["Cache-Control"] = "private, no-store"
    return _call(service.remove_logo)
