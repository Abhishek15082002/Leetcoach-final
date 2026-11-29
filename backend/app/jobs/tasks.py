"""Functions the WORKER runs. Each one opens its own DB session and LeetCode client,
reports progress into the job's `meta`, and returns a plain dict as the job result.
"""

from dataclasses import asdict
from typing import Any

from rq import get_current_job

from app.connectors.leetcode import Credentials, LeetCodeClient
from app.core.config import get_settings
from app.db.session import SessionLocal
from app.services.catalog_sync import sync_catalog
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
    # Cookies are NOT passed in as job arguments: job arguments are stored in Redis as
    # plain data. For now the worker reads the owner's cookies from its env; in step 7
    # each user's cookies will be stored encrypted in the database and loaded here.
    settings = get_settings()
    credentials = None
    if settings.leetcode_session and settings.leetcode_csrf_token:
        credentials = Credentials(settings.leetcode_session, settings.leetcode_csrf_token)

    with LeetCodeClient() as client, SessionLocal() as db:
        result = sync_user(
            db, client, username, credentials, on_progress=lambda pages: _report(pages=pages)
        )
    return asdict(result)
