"""Provision an operator-approved bidder account without an email provider."""

import argparse
import asyncio
import sys
from getpass import getpass

from pydantic import ValidationError
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import async_sessionmaker

from app.accounts.schemas import Register
from app.accounts.security import make_hash
from app.core.config import Settings
from app.db.models.account import User
from app.db.session import create_database_engine


async def provision(settings: Settings, body: Register) -> bool:
    settings.validate_process("api")
    engine = create_database_engine(settings)
    try:
        password_hash = await make_hash(body.password.get_secret_value())
        async with async_sessionmaker(engine).begin() as session:
            account = await session.scalar(
                insert(User)
                .values(
                    email=body.email,
                    full_name=body.full_name,
                    account_type=body.account_type,
                    password_hash=password_hash,
                )
                .on_conflict_do_nothing(index_elements=[User.email])
                .returning(User.id)
            )
            return account is not None
    finally:
        await engine.dispose()


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("Use an interactive terminal so the password is not echoed")
    password = getpass("Password: ")
    if password != getpass("Confirm password: "):
        parser.error("Passwords do not match")
    try:
        body = Register.model_validate(
            {"email": args.email, "full_name": args.name, "password": password}
        )
    except ValidationError:
        parser.error("Check the email, name, and password requirements")
    try:
        created = asyncio.run(provision(Settings(), body))
    except Exception:
        parser.exit(
            1, "Could not provision the account. Check service and process configuration.\n"
        )
    print("Account provisioned." if created else "An account already exists; no changes made.")
    return 0 if created else 1


if __name__ == "__main__":
    raise SystemExit(main())
