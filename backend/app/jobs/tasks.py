"""Functions the WORKER runs. Each one opens its own DB session and LeetCode client,
reports progress into the job's `meta`, and returns a plain dict as the job result.
"""

from dataclasses import asdict
from typing import Any

from rq import get_current_job

from app.analytics.loader import find_profile
from app.connectors.leetcode import Credentials, LeetCodeClient
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.catalog_sync import sync_catalog
from app.services.credentials import load_credentials, mark_expired
from app.services.user_sync import sync_user


def _report(**progress: Any) -> None:
    """Save progress on the running job, so GET /jobs/{id} can show it."""
    job = get_current_job()
    if job is not None:
        job.meta["progress"] = progress
        job.save_meta()


def run_catalog_sync() -> dict[str, Any]:
    with LeetCodeClient() as client, SessionLocal() as db:
        result = sync_catalog(
            db, client, on_progress=lambda done, total: _report(done=done, total=total)
        )
    return asdict(result)


def run_user_sync(username: str) -> dict[str, Any]:
    # Cookies are NEVER job arguments (those sit in Redis as plain data). The worker loads
    # the user's encrypted cookies from the database, or the owner's from .env as a fallback.
    with LeetCodeClient() as client, SessionLocal() as db:
        profile = find_profile(db, username)
        credentials = load_credentials(db, profile.id) if profile else None
        from_db = credentials is not None
        if credentials is None:
            settings = get_settings()
            if settings.leetcode_session and settings.leetcode_csrf_token:
                credentials = Credentials(settings.leetcode_session, settings.leetcode_csrf_token)

        result = sync_user(
            db, client, username, credentials, on_progress=lambda pages: _report(pages=pages)
        )
        if from_db and result.cookie_status == "invalid":
            mark_expired(db, profile.id)  # LeetCode logged them out -> ask user to reconnect
    return asdict(result)
