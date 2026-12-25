"""Durable, bounded credential-attempt budget for the local application."""

import time

from fastapi import HTTPException
from sqlalchemy import case, or_, update
from sqlalchemy.orm import Session

from app.models.auth_budget import AuthCredentialBudget

ATTEMPTS = 10
WINDOW = 60


def reserve_credential_attempt(engine, now: int | None = None):
    # Independent transaction: even failed credential checks consume an attempt.
    current = int(time.time()) if now is None else now
    model = AuthCredentialBudget
    expired = model.window_started <= current - WINDOW
    with Session(engine) as db, db.begin():
        result = db.execute(
            update(model)
            .where(model.id == 1, or_(expired, model.attempts < ATTEMPTS))
            .values(
                window_started=case((expired, current), else_=model.window_started),
                attempts=case((expired, 1), else_=model.attempts + 1),
            )
        )
        if result.rowcount != 1:
            if db.get(model, 1) is None:
                raise HTTPException(503, "Credential protection is unavailable.")
            raise HTTPException(
                429,
                "Too many credential attempts. Try again in one minute.",
                headers={"Retry-After": "60"},
            )
