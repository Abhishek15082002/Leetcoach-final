from collections.abc import Iterator

import fakeredis
import pytest
from fastapi.testclient import TestClient
from rq import Queue
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.routes.connect import get_leetcode_client
from app.connectors.leetcode import Credentials
from app.core.crypto import decrypt, encrypt
from app.jobs.queue import get_queue
from app.main import app
from app.models import LeetCodeCredential, Platform
from app.services.credentials import load_credentials, mark_expired

SESSION = "eyJhbGciOiJIUzI1NiJ9.session-cookie-value"
CSRF = "csrf-token-value-123"


class FakeLeetCode:
    def __init__(self, owner: str | None) -> None:
        self.owner = owner

    def get_signed_in_username(self, creds: Credentials) -> str | None:
        return self.owner


@pytest.fixture
def setup(db: Session, client: TestClient) -> Iterator[dict]:
    db.add(Platform(slug="leetcode", name="LeetCode"))
    db.commit()
    queue = Queue("sync", connection=fakeredis.FakeRedis())
    state = {"leetcode": FakeLeetCode("Rahul"), "queue": queue}
    app.dependency_overrides[get_leetcode_client] = lambda: state["leetcode"]
    app.dependency_overrides[get_queue] = lambda: state["queue"]
    yield state


def connect(client: TestClient, user: str = "rahul"):
    return client.post(f"/users/{user}/connect", json={"session": SESSION, "csrf_token": CSRF})


def test_encrypt_roundtrip_and_tamper() -> None:
    token = encrypt("secret")
    assert token != "secret" and decrypt(token) == "secret"
    assert decrypt(token[:-4] + "AAAA") is None  # tampered -> rejected, not garbage


def test_connect_stores_encrypted_and_starts_full_sync(
    client: TestClient, db: Session, setup: dict
) -> None:
    response = connect(client)

    assert response.status_code == 201
    assert response.json()["job_id"] == "user-sync-rahul"
    assert len(setup["queue"]) == 1
    row = db.scalar(select(LeetCodeCredential))
    assert SESSION not in row.session_encrypted and CSRF not in row.csrf_encrypted
    assert load_credentials(db, row.profile_id) == Credentials(SESSION, CSRF)
    assert SESSION not in response.text  # never echoed back


def test_cookies_of_someone_else_are_refused(client: TestClient, db: Session, setup) -> None:
    setup["leetcode"].owner = "someone_else"

    response = connect(client)

    assert response.status_code == 400
    assert "someone_else" in response.json()["detail"]
    assert db.scalar(select(LeetCodeCredential)) is None


def test_invalid_cookies_are_refused(client: TestClient, db: Session, setup) -> None:
    setup["leetcode"].owner = None
    assert connect(client).status_code == 400
    assert db.scalar(select(LeetCodeCredential)) is None


def test_status_expiry_and_disconnect(client: TestClient, db: Session, setup) -> None:
    assert client.get("/users/rahul/connect").json()["connected"] is False
    connect(client)
    assert client.get("/users/rahul/connect").json()["connected"] is True

    row = db.scalar(select(LeetCodeCredential))
    mark_expired(db, row.profile_id)
    status = client.get("/users/rahul/connect").json()
    assert (status["connected"], status["expired"]) == (False, True)
    assert load_credentials(db, row.profile_id) is None

    assert client.delete("/users/rahul/connect").status_code == 204
    assert db.scalar(select(LeetCodeCredential)) is None


def test_too_short_values_are_rejected(client: TestClient, setup) -> None:
    response = client.post("/users/rahul/connect", json={"session": "x", "csrf_token": "y"})
    assert response.status_code == 422
