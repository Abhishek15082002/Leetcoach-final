"""User sync: download a LeetCode user's submissions and link them to our problem catalog.

Two modes:
  public -> works for ANY username, but LeetCode only reveals the last ~20 accepted solves.
  full   -> uses the user's own cookies: complete history, wrong attempts included.

Incremental: we remember LeetCode's submission ids, so a re-sync only adds what's new.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Literal, Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.leetcode import Credentials, SubmissionPage, SubmissionRecord
from app.models import Problem, Profile, Submission
from app.recommender.service import record_outcomes
from app.services.catalog_sync import get_or_create_leetcode


class UserNotFoundError(Exception):
    pass


class SubmissionSource(Protocol):
    """What user sync needs from LeetCode (real client or a fake in tests)."""

    def username_exists(self, username: str) -> bool: ...
    def get_recent_accepted(self, username: str, limit: int = 20) -> list[SubmissionRecord]: ...
    def get_signed_in_username(self, credentials: Credentials) -> str | None: ...
    def get_submission_page(
        self, credentials: Credentials, offset: int = 0, last_key: str | None = None
    ) -> SubmissionPage: ...


@dataclass
class UserSyncResult:
    mode: Literal["public", "full"]
    fetched: int = 0
    added: int = 0
    unknown_problems: int = 0  # slug not in our catalog yet -> run the catalog sync
    recommendations_solved: int = 0  # our earlier recommendations that are now solved
    cookie_status: Literal["ok", "invalid", "mismatch"] | None = None  # None = no cookies given
    warnings: list[str] = field(default_factory=list)


def sync_user(
    db: Session,
    source: SubmissionSource,
    username: str,
    credentials: Credentials | None = None,
    *,
    max_pages: int = 500,  # safety limit: 500 pages x 20 = 10,000 submissions
    on_progress: Callable[[int], None] | None = None,  # called with "pages read so far"
) -> UserSyncResult:
    if not source.username_exists(username):
        raise UserNotFoundError(f"LeetCode user '{username}' does not exist")

    platform = get_or_create_leetcode(db)
    profile = _get_or_create_profile(db, platform.id, username)

    # Ids we already stored for this user -> lets us skip them and stop early.
    known_ids = set(
        db.scalars(select(Submission.external_id).where(Submission.profile_id == profile.id))
    )
    slug_to_problem_id = {
        slug: problem_id
        for slug, problem_id in db.execute(
            select(Problem.slug, Problem.id).where(Problem.platform_id == platform.id)
        )
    }

    # Decide the mode. SAFETY: only use cookies if they belong to THIS username,
    # otherwise one person's history could be saved under someone else's name.
    result = UserSyncResult(mode="public")
    if credentials is not None:
        owner = source.get_signed_in_username(credentials)
        if owner is None:
            result.cookie_status = "invalid"
            result.warnings.append("Cookies are expired or invalid - used public sync.")
        elif owner.lower() != username.lower():
            result.cookie_status = "mismatch"
            result.warnings.append(f"Cookies belong to '{owner}', not '{username}' - used public.")
        else:
            result.cookie_status = "ok"
            result.mode = "full"

    if result.mode == "full":
        records = _fetch_full_history(source, credentials, known_ids, max_pages, on_progress)
    else:
        records = source.get_recent_accepted(username)

    new_accepted: list[tuple[int, datetime]] = []
    for record in records:
        result.fetched += 1
        if record.id in known_ids:
            continue
        problem_id = slug_to_problem_id.get(record.slug)
        if problem_id is None:
            result.unknown_problems += 1
            continue
        db.add(
            Submission(
                profile_id=profile.id,
                problem_id=problem_id,
                external_id=record.id,
                status=record.status,
                language=record.lang,
                submitted_at=record.submitted_at,
            )
        )
        known_ids.add(record.id)
        result.added += 1
        if record.status == "Accepted":
            new_accepted.append((problem_id, record.submitted_at))

    db.flush()
    result.recommendations_solved = record_outcomes(db, profile.id, new_accepted)

    if result.mode == "full":
        profile.history_mode = "full"  # once we have the full history, it stays full
    profile.last_synced_at = datetime.now(UTC)
    db.commit()
    return result


def _fetch_full_history(
    source: SubmissionSource,
    credentials: Credentials,
    known_ids: set[str],
    max_pages: int,
    on_progress: Callable[[int], None] | None = None,
) -> list[SubmissionRecord]:
    """Walk the history newest -> oldest. Stop at the first page with nothing new on it:
    everything older than that was saved by a previous sync."""
    records: list[SubmissionRecord] = []
    offset, last_key = 0, None
    for pages_read in range(1, max_pages + 1):
        page = source.get_submission_page(credentials, offset=offset, last_key=last_key)
        new = [s for s in page.submissions if s.id not in known_ids]
        records.extend(new)
        if on_progress:
            on_progress(pages_read)
        if not page.has_next or (known_ids and not new):
            break
        offset += len(page.submissions)
        last_key = page.last_key
    return records


def get_or_create_profile(db: Session, username: str) -> Profile:
    return _get_or_create_profile(db, get_or_create_leetcode(db).id, username)


def _get_or_create_profile(db: Session, platform_id: int, username: str) -> Profile:
    profile = db.scalar(
        select(Profile).where(Profile.platform_id == platform_id, Profile.username == username)
    )
    if profile is None:
        profile = Profile(platform_id=platform_id, username=username)
        db.add(profile)
        db.flush()
    return profile
