"""Change only the authenticated user's own account; revoke every session."""

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.auth_security import normalize_username
from app.models.auth import AuthSession, AuthUser
from app.services import auth_service


class SessionEnded(Exception):
    pass


class WrongPassword(Exception):
    pass


class UsernameTaken(Exception):
    pass


def update_account(
    db: Session,
    *,
    raw_session: str | None,
    user_id: str,
    username: str,
    display_name: str,
    current_password: str,
    new_password: str | None,
) -> str:
    user = db.scalar(select(AuthUser).where(AuthUser.id == user_id).with_for_update())
    # Revalidate the session after taking the user lock, including after a
    # concurrent CLI reset/disable or a previously completed account update.
    identity = auth_service.resolve(db, raw_session)
    if user is None or identity is None or identity.id != user.id:
        raise SessionEnded
    if not auth_service.verify_password(current_password, user.password_hash):
        raise WrongPassword

    username = normalize_username(username)
    display_name = display_name.strip()
    if not 1 <= len(display_name) <= 120:
        raise ValueError("Display name must be 1–120 characters.")
    if new_password is not None and not 12 <= len(new_password) <= 128:
        raise ValueError("New password must be 12–128 characters.")
    if (
        username == user.username
        and display_name == user.display_name
        and new_password is None
    ):
        raise ValueError("No account changes to save.")
    if db.scalar(
        select(AuthUser.id).where(AuthUser.username == username, AuthUser.id != user.id)
    ):
        raise UsernameTaken
    user.username = username
    user.display_name = display_name
    if new_password is not None:
        user.password_hash = auth_service.hash_password(new_password)
    db.flush()
    db.execute(delete(AuthSession).where(AuthSession.user_id == user.id))
    return username
