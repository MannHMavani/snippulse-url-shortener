#!/usr/bin/env python3
"""CLI utility to promote or demote an administrator account by email."""

import argparse
import asyncio
import os
import sys

# Ensure src/ is on Python search path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.ext.asyncio import AsyncSession  # noqa: E402

from core.database import close_db_pool, get_session_factory  # noqa: E402
from core.models.user import User  # noqa: E402


async def update_admin_status(email: str, is_admin: bool) -> bool:
    normalized_email = email.strip().lower()
    session_factory = get_session_factory()
    async with session_factory() as session:
        session: AsyncSession
        stmt = select(User).where(User.email == normalized_email, User.deleted.is_not(True))
        result = await session.execute(stmt)
        user = result.scalar_one_or_none()
        if user is None:
            print(f"Error: User with email '{normalized_email}' not found.", file=sys.stderr)
            return False

        if user.is_admin == is_admin:
            status = "already an administrator" if is_admin else "already a regular user"
            print(f"Notice: User '{normalized_email}' is {status}.")
            return True

        user.is_admin = is_admin
        await session.commit()
        action = "promoted to administrator" if is_admin else "demoted to regular user"
        print(f"Success: User '{normalized_email}' has been {action}.")
        return True


async def main() -> None:
    parser = argparse.ArgumentParser(
        description="Grant or revoke administrator privileges for a user."
    )
    parser.add_argument("email", help="Account email address")
    parser.add_argument(
        "--revoke",
        action="store_true",
        help="Revoke admin privileges (demote to normal user)",
    )
    args = parser.parse_args()

    try:
        success = await update_admin_status(args.email, is_admin=not args.revoke)
        if not success:
            sys.exit(1)
    finally:
        await close_db_pool()


if __name__ == "__main__":
    asyncio.run(main())
