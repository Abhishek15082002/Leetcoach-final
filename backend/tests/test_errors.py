"""Outages and nonsense input give a clear message, never "Internal Server Error"."""

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import OperationalError

from app.api.routes import practice
from app.api.routes.connect import get_leetcode_client
from app.connectors.leetcode import LeetCodeClient
from app.db.session import get_db
from app.main import app
from app.models import LeetCodeCredential


def leetcode_that(answer) -> None:
    transport = httpx.MockTransport(answer)
    app.dependency_overrides[get_leetcode_client] = lambda: LeetCodeClient(
        transport=transport, max_attempts=2, backoff=0
    )
    practice._totals_cache.clear()


def offline(request: httpx.Request) -> httpx.Response:
    raise httpx.ConnectError("no internet")


@pytest.mark.parametrize(("answer", "words"), [
    (lambda r: httpx.Response(503), "busy"),
    (lambda r: httpx.Response(429), "busy"),
    (lambda r: httpx.Response(403), "refused"),
    (lambda r: httpx.Response(200, text="<html>blocked</html>"), "can't read"),
    (offline, "internet"),
])
def test_leetcode_outage(client: TestClient, answer, words: str) -> None:
    leetcode_that(answer)
    body = {"session": "s" * 30, "csrf_token": "c" * 30}
    for response in (client.get("/users/x/totals"), client.get("/users/x-out/contests"),
                     client.post("/users/x/connect", json=body)):
        assert response.status_code == 502
        assert words in response.json()["detail"]


def test_database_down(client: TestClient) -> None:
    def broken():
        raise OperationalError("select 1", {}, Exception("connection refused"))

    app.dependency_overrides[get_db] = broken
    response = client.get("/users/rahul/summary")
    assert response.status_code == 503
    assert "Docker" in response.json()["detail"]


@pytest.mark.parametrize("path", [
    "/users/%00/summary", "/sheets/a%00b", "/users/x/activity?tz=%00", "/jobs/%20", "/jobs/%F0%9F",
    "/users/rahul/activity?tz=Asia", "/users/rahul/plan?tz=../../x", f"/static/{'x' * 5000}",
    "/static/%3Cscript%3E", "/static/..%2f..%2f.env",
])
def test_nonsense_addresses(client: TestClient, path: str) -> None:
    assert client.get(path).status_code in (400, 404)


@pytest.mark.parametrize("session", ["é" * 300, "a\r\nX-Evil: 1" + "b" * 50, "x" * 9000])
def test_bad_cookies_are_refused_and_never_repeated(client: TestClient, session: str) -> None:
    body = {"session": session, "csrf_token": "c" * 30}
    response = client.post("/users/rahul/connect", json=body)
    assert response.status_code == 422
    assert session[:20] not in response.text and "input" not in response.json()["detail"][0]


def test_database_accepts_cookies_of_any_length() -> None:
    """SQLite ignores String(2000), real Postgres does not: so check the column itself."""
    table = LeetCodeCredential.__table__
    assert table.c.session_encrypted.type.length is None
    assert table.c.csrf_encrypted.type.length is None
