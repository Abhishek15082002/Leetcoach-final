"""API tests for background jobs. A fake in-memory Redis replaces the real one,
so no Docker, no worker and no LeetCode are needed."""

from collections.abc import Iterator

import fakeredis
import pytest
from fastapi.testclient import TestClient
from rq import Queue

from app.jobs.queue import get_queue
from app.main import app


@pytest.fixture
def queue() -> Iterator[Queue]:
    q = Queue("sync", connection=fakeredis.FakeRedis())
    app.dependency_overrides[get_queue] = lambda: q
    yield q
    app.dependency_overrides.clear()


@pytest.fixture
def api(queue: Queue) -> TestClient:
    return TestClient(app)


def test_user_sync_is_queued_not_run(api: TestClient, queue: Queue) -> None:
    response = api.post("/sync/users/Rahul")

    assert response.status_code == 202  # 202 = "accepted, will do it later"
    assert response.json() == {"job_id": "user-sync-rahul", "already_running": False}
    job = queue.fetch_job("user-sync-rahul")
    assert job.func_name == "app.jobs.tasks.run_user_sync"
    assert job.args == ("Rahul",)


def test_double_click_does_not_start_a_second_job(api: TestClient, queue: Queue) -> None:
    api.post("/sync/users/rahul")
    second = api.post("/sync/users/rahul")

    assert second.json()["already_running"] is True
    assert len(queue) == 1


def test_job_status_shows_progress(api: TestClient, queue: Queue) -> None:
    job_id = api.post("/sync/catalog").json()["job_id"]
    job = queue.fetch_job(job_id)
    job.meta["progress"] = {"done": 400, "total": 4128}  # what the worker would write
    job.save_meta()

    body = api.get(f"/jobs/{job_id}").json()

    assert body["status"] == "queued"
    assert body["progress"] == {"done": 400, "total": 4128}


def test_unknown_job_is_404(api: TestClient) -> None:
    assert api.get("/jobs/nope").status_code == 404


def test_similar_names_get_their_own_job(api: TestClient) -> None:
    ids = {api.post(f"/sync/users/{name}").json()["job_id"] for name in ("a.b", "a_b", "a-b")}
    assert len(ids) == 3
    for job_id in ids:
        assert api.get(f"/jobs/{job_id}").status_code == 200


def test_absurdly_long_name_is_refused(api: TestClient, queue: Queue) -> None:
    assert api.post(f"/sync/users/{'x' * 101}").status_code == 404
    assert len(queue) == 0
