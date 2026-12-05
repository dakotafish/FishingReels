"""Admin commands. Run inside the backend container:

    docker compose exec backend python -m app.cli make-admin <email>
    docker compose exec backend python -m app.cli link-angler <email> <angler-slug>

The user must have signed in at least once (that's what creates their User).
"""

import argparse
import asyncio
import sys

from app.core.db import SessionLocal
from app.repositories.angler import AnglerRepository
from app.repositories.user import UserRepository
from app.services.auth_service import AdminActionError, AuthService


async def _run(args: argparse.Namespace) -> None:
    async with SessionLocal() as db:
        service = AuthService(
            user_repo=UserRepository(db), angler_repo=AnglerRepository(db), db=db
        )
        if args.command == "make-admin":
            await service.make_admin(args.email)
            print(f"{args.email} is now an admin.")
        elif args.command == "link-angler":
            await service.link_angler(args.email, args.slug)
            print(f"{args.email} now owns angler {args.slug!r}.")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.cli")
    sub = parser.add_subparsers(dest="command", required=True)

    make_admin = sub.add_parser("make-admin", help="Grant a user admin rights.")
    make_admin.add_argument("email")

    link = sub.add_parser(
        "link-angler",
        help="Point a user's claim at an existing angler profile (replacing "
        "their unused auto-created one).",
    )
    link.add_argument("email")
    link.add_argument("slug")

    args = parser.parse_args(argv)
    try:
        asyncio.run(_run(args))
    except AdminActionError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
