"""Sync one user from the terminal:  python -m app.scripts.sync_user <username>

Full history: put your own cookies in backend/.env (never committed):
    LEETCODE_SESSION=...
    LEETCODE_CSRF_TOKEN=...
"""

import sys

from app.connectors.leetcode import Credentials, LeetCodeClient
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.user_sync import UserNotFoundError, sync_user


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python -m app.scripts.sync_user <leetcode-username>")
    username = sys.argv[1]

    settings = get_settings()
    credentials = None
    if settings.leetcode_session and settings.leetcode_csrf_token:
        credentials = Credentials(settings.leetcode_session, settings.leetcode_csrf_token)

    with LeetCodeClient() as client, SessionLocal() as db:
        try:
            result = sync_user(db, client, username, credentials)
        except UserNotFoundError as e:
            sys.exit(f"Error: {e}")

    print(f"Mode: {result.mode}")
    for warning in result.warnings:
        print(f"Warning: {warning}")
    print(f"Fetched {result.fetched} | added {result.added} | "
          f"unknown problems {result.unknown_problems}")


if __name__ == "__main__":
    main()
