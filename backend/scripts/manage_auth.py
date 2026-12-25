"""Local operator CLI: no public registration and no password command-line flags."""

import argparse
from getpass import getpass

from sqlalchemy import select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.db.session import engine
from app.models.auth import AuthUser
from app.services import auth_service, user_admin_service


def password():
    first = getpass("Password (at least 12 characters): ")
    if first != getpass("Confirm password: "):
        raise ValueError("Passwords do not match.")
    return first


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    create = sub.add_parser("create")
    create.add_argument("username")
    create.add_argument("--name", required=True)
    for command in ("reset-password", "disable", "enable"):
        sub.add_parser(command).add_argument("username")
    sub.add_parser("grant-owner").add_argument("username")
    sub.add_parser("list")
    args = parser.parse_args()
    try:
        with Session(engine) as db, db.begin():
            if args.command == "create":
                auth_service.create_user(db, args.username, args.name, password())
            elif args.command == "grant-owner":
                user_admin_service.grant_owner(db, args.username)
            elif args.command == "reset-password":
                auth_service.reset_password(db, args.username, password())
            elif args.command in {"disable", "enable"}:
                auth_service.set_active(db, args.username, args.command == "enable")
            else:
                for user in db.scalars(select(AuthUser).order_by(AuthUser.username)):
                    print(
                        user.username,
                        user.display_name,
                        "active" if user.is_active else "disabled",
                        "owner" if user.is_owner else "staff",
                    )
        if args.command != "list":
            print("Account updated.")
    except (ValueError, SQLAlchemyError) as exc:
        # Avoid printing DB connection details or secrets.
        parser.exit(
            1,
            f"{exc if isinstance(exc, ValueError) else 'Database operation failed.'}\n",
        )


if __name__ == "__main__":
    main()
