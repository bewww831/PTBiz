"""Owner-only staff management. No public registration or role editing."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.auth_security import normalize_username
from app.models.auth import AuthSession, AuthUser
from app.services import auth_service


class SessionEnded(Exception):
    pass


class Forbidden(Exception):
    pass


class NotFound(Exception):
    pass


class WrongPassword(Exception):
    pass


def account_data(user):
    return {
        "id": user.id,
        "username": user.username,
        "display_name": user.display_name,
        "is_active": user.is_active,
        "is_owner": user.is_owner,
    }


def actor(db, raw_session, expected_id, *, lock=False):
    query = select(AuthUser).where(AuthUser.id == expected_id)
    if lock:
        query = query.with_for_update()
    user = db.scalar(query)
    identity = auth_service.resolve(db, raw_session)
    if user is None or identity is None or identity.id != user.id:
        raise SessionEnded
    return user


def require_owner(db, raw_session, expected_id, password=None, *, lock=False):
    user = actor(db, raw_session, expected_id, lock=lock)
    if not user.is_owner:
        raise Forbidden
    if password is not None and not auth_service.verify_password(
        password, user.password_hash
    ):
        raise WrongPassword
    return user


def list_users(db, raw_session, expected_id):
    require_owner(db, raw_session, expected_id)
    return [
        account_data(user)
        for user in db.scalars(select(AuthUser).order_by(AuthUser.username))
    ]


def create_staff(db, raw_session, expected_id, data):
    require_owner(db, raw_session, expected_id, data.owner_password, lock=True)
    auth_service.create_user(db, data.username, data.display_name, data.password)
    db.flush()
    user = db.scalar(
        select(AuthUser).where(AuthUser.username == normalize_username(data.username))
    )
    return account_data(user)


def edit_staff(db, raw_session, expected_id, target_id, data):
    require_owner(db, raw_session, expected_id, data.owner_password, lock=True)
    target = db.scalar(
        select(AuthUser).where(AuthUser.id == target_id).with_for_update()
    )
    if target is None:
        raise NotFound
    if target.is_owner or target.id == expected_id:
        raise Forbidden
    username = normalize_username(data.username)
    name = data.display_name.strip()
    if not 1 <= len(name) <= 120:
        raise ValueError("Display name must be 1–120 characters.")
    if db.scalar(
        select(AuthUser.id).where(
            AuthUser.username == username, AuthUser.id != target.id
        )
    ):
        raise ValueError("Username is already in use.")
    changed = (
        target.username != username
        or target.display_name != name
        or target.is_active != data.is_active
        or data.new_password is not None
    )
    if changed:
        target.username = username
        target.display_name = name
        target.is_active = data.is_active
        if data.new_password is not None:
            target.password_hash = auth_service.hash_password(data.new_password)
        db.execute(delete(AuthSession).where(AuthSession.user_id == target.id))
    db.flush()
    return account_data(target)


def grant_owner(db: Session, username: str):
    """Trusted local operator CLI only; never infer ownership from a username."""
    user = db.scalar(
        select(AuthUser)
        .where(AuthUser.username == normalize_username(username))
        .with_for_update()
    )
    if user is None or not user.is_active:
        raise ValueError("Choose an existing active account.")
    if not user.is_owner:
        user.is_owner = True
        db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
