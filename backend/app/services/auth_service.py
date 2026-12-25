"""Authentication operations; all sessions have an absolute eight-hour lifetime."""

import time
from dataclasses import dataclass

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.auth_security import (
    DUMMY,
    csrf_token,
    hash_password,
    new_token,
    normalize_username,
    token_digest,
    verify_password,
)
from app.models.auth import AuthSession, AuthUser

SESSION_SECONDS = 8 * 60 * 60


@dataclass(frozen=True)
class Identity:
    id: str
    username: str
    display_name: str
    csrf: str
    expires_at: int

    def payload(self):
        return {
            "id": self.id,
            "username": self.username,
            "display_name": self.display_name,
            "csrf": self.csrf,
            "expires_at": self.expires_at,
        }


def authenticate(db: Session, username: str, password: str, now: int | None = None):
    try:
        name = normalize_username(username)
    except ValueError:
        name = ""
    current = int(time.time()) if now is None else now
    user = db.scalar(
        select(AuthUser).where(AuthUser.username == name).with_for_update()
    )
    valid = verify_password(password, user.password_hash if user else DUMMY)
    if not user or not user.is_active or not valid:
        return None
    raw = new_token()
    db.execute(delete(AuthSession).where(AuthSession.expires_at <= current))
    db.add(
        AuthSession(
            token_digest=token_digest(raw),
            user_id=user.id,
            expires_at=current + SESSION_SECONDS,
        )
    )
    return raw, Identity(
        user.id,
        user.username,
        user.display_name,
        csrf_token(raw),
        current + SESSION_SECONDS,
    )


def resolve(db: Session, raw: str | None, now: int | None = None) -> Identity | None:
    digest = token_digest(raw)
    if digest is None:
        return None
    current = int(time.time()) if now is None else now
    row = db.execute(
        select(AuthUser, AuthSession.expires_at)
        .join(AuthSession, AuthSession.user_id == AuthUser.id)
        .where(
            AuthSession.token_digest == digest,
            AuthSession.expires_at > current,
            AuthUser.is_active.is_(True),
        )
    ).one_or_none()
    if row is None:
        return None
    user, expires_at = row
    return Identity(
        user.id, user.username, user.display_name, csrf_token(raw), expires_at
    )


def revoke(db: Session, raw: str | None):
    digest = token_digest(raw)
    if digest:
        db.execute(delete(AuthSession).where(AuthSession.token_digest == digest))


def create_user(db: Session, username: str, display_name: str, password: str):
    username = normalize_username(username)
    display_name = display_name.strip()
    if not 1 <= len(display_name) <= 120:
        raise ValueError("Display name must be 1–120 characters.")
    if db.scalar(select(AuthUser.id).where(AuthUser.username == username)):
        raise ValueError("Account already exists.")
    db.add(
        AuthUser(
            username=username,
            display_name=display_name,
            password_hash=hash_password(password),
            is_active=True,
        )
    )


def reset_password(db: Session, username: str, password: str):
    user = db.scalar(
        select(AuthUser)
        .where(AuthUser.username == normalize_username(username))
        .with_for_update()
    )
    if not user:
        raise ValueError("Account not found.")
    user.password_hash = hash_password(password)
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))


def set_active(db: Session, username: str, active: bool):
    user = db.scalar(
        select(AuthUser)
        .where(AuthUser.username == normalize_username(username))
        .with_for_update()
    )
    if not user:
        raise ValueError("Account not found.")
    user.is_active = active
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
