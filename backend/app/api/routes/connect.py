"""Connect a LeetCode account (cookies) to unlock the FULL history.

POST   /users/{username}/connect   {"session": "...", "csrf_token": "..."}
GET    /users/{username}/connect   -> connected? expired?
DELETE /users/{username}/connect   -> forget the cookies

Safety:
  * cookies are verified with LeetCode first, and only accepted if they belong to {username}
  * stored encrypted; never returned by any endpoint, never logged, never put in a job
"""

from collections.abc import Iterator
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from pydantic import BaseModel, ConfigDict, Field
from rq import Queue
from sqlalchemy.orm import Session

from app.analytics.loader import find_profile
from app.api.routes.sync import start_user_sync
from app.connectors.leetcode import Credentials, LeetCodeClient
from app.db.session import get_db
from app.jobs.queue import get_queue
from app.services.credentials import credential_status, delete_credentials, save_credentials
from app.services.user_sync import get_or_create_profile

router = APIRouter(prefix="/users", tags=["connect"])


def get_leetcode_client() -> Iterator[LeetCodeClient]:
    """FastAPI dependency (tests swap in a fake)."""
    # Somebody is waiting for the page, so give up sooner than a background sync would.
    with LeetCodeClient(timeout=8, max_attempts=2) as client:
        yield client


DbSession = Annotated[Session, Depends(get_db)]
Client = Annotated[LeetCodeClient, Depends(get_leetcode_client)]
JobQueue = Annotated[Queue, Depends(get_queue)]


COOKIE = r"^[\x21-\x7e]+$"  # visible ASCII: all a cookie may contain, so no header tricks


class ConnectRequest(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)

    session: str = Field(min_length=20, max_length=8000, pattern=COOKIE,
                         description="LEETCODE_SESSION cookie")
    csrf_token: str = Field(min_length=10, max_length=500, pattern=COOKIE,
                            description="csrftoken cookie")


class ConnectStatus(BaseModel):
    connected: bool
    expired: bool = False
    verified_at: datetime | None = None
    job_id: str | None = None  # the full-history sync we started


@router.post("/{username}/connect", status_code=201)
def connect(
    username: str, body: ConnectRequest, db: DbSession, client: Client, queue: JobQueue
) -> ConnectStatus:
    creds = Credentials(session=body.session, csrf_token=body.csrf_token)
    owner = client.get_signed_in_username(creds)
    if owner is None:
        raise HTTPException(400, "LeetCode didn't accept these cookies - copy them again "
                                 "while logged in to leetcode.com.")
    if owner.lower() != username.lower():
        raise HTTPException(400, f"These cookies belong to '{owner}', not '{username}'.")

    profile = get_or_create_profile(db, owner)
    save_credentials(db, profile.id, creds)
    job = start_user_sync(username, queue)  # pull the full history right away
    return ConnectStatus(connected=True, verified_at=datetime.now().astimezone(), job_id=job.job_id)


@router.get("/{username}/connect")
def connect_status(username: str, db: DbSession) -> ConnectStatus:
    profile = find_profile(db, username)
    row = credential_status(db, profile.id) if profile else None
    if row is None:
        return ConnectStatus(connected=False)
    return ConnectStatus(
        connected=not row.expired, expired=row.expired, verified_at=row.verified_at
    )


@router.delete("/{username}/connect", status_code=204)
def disconnect(username: str, db: DbSession) -> Response:
    profile = find_profile(db, username)
    if profile is not None:
        delete_credentials(db, profile.id)
    return Response(status_code=204)
