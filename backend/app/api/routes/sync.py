"""Start syncs in the background and check on them.

POST /sync/catalog            -> {"job_id": "..."}   (answers instantly)
POST /sync/users/{username}   -> {"job_id": "..."}
GET  /jobs/{job_id}           -> status, progress, result or error
"""

import hashlib
import re
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from rq import Queue
from rq.exceptions import NoSuchJobError
from rq.job import Job, JobStatus

from app.jobs.queue import get_queue
from app.jobs.tasks import run_catalog_sync, run_user_sync

router = APIRouter(tags=["sync"])

JobQueue = Annotated[Queue, Depends(get_queue)]

# A job still waiting or running -> don't start a second copy of it.
ACTIVE = {JobStatus.QUEUED, JobStatus.STARTED, JobStatus.SCHEDULED, JobStatus.DEFERRED}


class JobCreated(BaseModel):
    job_id: str
    already_running: bool = False


class JobInfo(BaseModel):
    job_id: str
    status: str  # queued -> started -> finished | failed
    progress: dict[str, Any] | None = None
    result: dict[str, Any] | None = None
    error: str | None = None


def _enqueue_once(queue: Queue, job_id: str, func, *args, timeout: str) -> JobCreated:
    """Fixed job ids ("user-sync-rahul") make double-clicks harmless: if that job is
    already queued/running we return it instead of starting a duplicate."""
    try:
        existing = Job.fetch(job_id, connection=queue.connection)
        if existing.get_status() in ACTIVE:
            return JobCreated(job_id=job_id, already_running=True)
    except NoSuchJobError:
        pass
    queue.enqueue(func, *args, job_id=job_id, job_timeout=timeout, result_ttl=86400)
    return JobCreated(job_id=job_id)


@router.post("/sync/catalog", status_code=202)
def start_catalog_sync(queue: JobQueue) -> JobCreated:
    return _enqueue_once(queue, "catalog-sync", run_catalog_sync, timeout="15m")


@router.post("/sync/users/{username}", status_code=202)
def start_user_sync(username: str, queue: JobQueue) -> JobCreated:
    if len(username) > 100:
        raise HTTPException(404, "that isn't a LeetCode username")
    # RQ job ids may only use letters, digits, "_" and "-". The extra code keeps "a.b" and
    # "a_b" apart: they are different people.
    name = username.lower()
    safe = re.sub(r"[^a-z0-9_-]", "_", name)
    if safe != name:
        safe += "-" + hashlib.sha256(name.encode()).hexdigest()[:8]
    job_id = f"user-sync-{safe}"
    return _enqueue_once(queue, job_id, run_user_sync, username, timeout="30m")


@router.get("/jobs/{job_id}")
def get_job(job_id: str, queue: JobQueue) -> JobInfo:
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,200}", job_id):  # RQ crashes on anything else
        raise HTTPException(status_code=404, detail="job not found")
    try:
        job = Job.fetch(job_id, connection=queue.connection)
    except NoSuchJobError:
        raise HTTPException(status_code=404, detail="job not found") from None

    status = job.get_status()
    info = JobInfo(job_id=job_id, status=str(status.value), progress=job.meta.get("progress"))
    if status == JobStatus.FINISHED:
        info.result = job.return_value()
    elif status == JobStatus.FAILED:
        # Show only the last line ("UserNotFoundError: ..."), not the whole traceback.
        lines = (job.latest_result().exc_string or "job failed").strip().splitlines()
        info.error = lines[-1]
    return info
