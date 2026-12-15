"""Tests for the LeetCode client. They never touch the internet: a fake transport
answers instead of LeetCode, so tests are fast and always give the same result."""

import httpx
import pytest

from app.connectors.leetcode import Credentials, LeetCodeClient, LeetCodeError

PROBLEM = {
    "questionFrontendId": "1",
    "title": "Two Sum",
    "titleSlug": "two-sum",
    "difficulty": "Easy",
    "acRate": 55.1,
    "isPaidOnly": False,
    "topicTags": [{"name": "Array", "slug": "array"}, {"name": "Hash Table", "slug": "hash-table"}],
}


def make_client(handler) -> LeetCodeClient:
    return LeetCodeClient(transport=httpx.MockTransport(handler), backoff=0)


def test_catalog_page_is_parsed_into_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"data": {"questionList": {"totalNum": 1, "data": [PROBLEM]}}}
        return httpx.Response(200, json=body)

    page = make_client(handler).get_catalog_page()

    assert page.total == 1
    p = page.problems[0]
    assert (p.slug, p.difficulty, p.ac_rate) == ("two-sum", "Easy", 55.1)
    assert [t.slug for t in p.topic_tags] == ["array", "hash-table"]


def test_retries_on_server_error_then_succeeds() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        if calls["n"] < 3:
            return httpx.Response(503)  # LeetCode hiccup
        return httpx.Response(200, json={"data": {"matchedUser": {"username": "x"}}})

    assert make_client(handler).username_exists("x") is True
    assert calls["n"] == 3  # failed twice, worked on the 3rd try


def test_gives_up_after_max_attempts() -> None:
    calls = {"n": 0}

    def handler(request: httpx.Request) -> httpx.Response:
        calls["n"] += 1
        return httpx.Response(429)  # always rate-limited

    with pytest.raises(Exception, match="429"):
        make_client(handler).username_exists("x")
    assert calls["n"] == 4


def test_graphql_error_is_raised() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"errors": [{"message": "bad query"}], "data": None})

    with pytest.raises(LeetCodeError, match="bad query"):
        make_client(handler).username_exists("x")


def test_unknown_user_returns_false() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"matchedUser": None}})

    assert make_client(handler).username_exists("nobody_here_123") is False


def test_unknown_user_error_from_real_leetcode_returns_false() -> None:
    # Found during a live run: LeetCode replies with an error, not matchedUser=None.
    def handler(request: httpx.Request) -> httpx.Response:
        body = {"errors": [{"message": "That user does not exist."}], "data": {"matchedUser": None}}
        return httpx.Response(200, json=body)

    assert make_client(handler).username_exists("nobody_here_123") is False


def test_cookies_are_sent_only_when_given() -> None:
    seen: list[str | None] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("x-csrftoken"))
        data = {
            "userStatus": {"username": "r", "isSignedIn": True},
            "matchedUser": {"username": "r"},
        }
        return httpx.Response(200, json={"data": data})

    client = make_client(handler)
    assert client.get_signed_in_username(Credentials("sess", "tok")) == "r"
    client.username_exists("r")  # public call afterwards must NOT carry the cookie
    assert seen == ["tok", None]


def test_public_totals_are_read_and_sorted() -> None:
    def tag(slug: str, n: int) -> dict:
        return {"tagName": slug.title(), "tagSlug": slug, "problemsSolved": n}

    user = {
        "submitStatsGlobal": {"acSubmissionNum": [
            {"difficulty": "All", "count": 5}, {"difficulty": "Easy", "count": 3},
            {"difficulty": "Medium", "count": 2}, {"difficulty": "Hard", "count": 0}]},
        "tagProblemCounts": {"fundamental": [tag("array", 2)], "intermediate": [tag("tree", 4)],
                             "advanced": [tag("trie", 0)]},
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": {"matchedUser": user}})

    totals = make_client(handler).get_public_totals("x")
    assert totals.solved == 5
    assert totals.by_difficulty == {"Easy": 3, "Medium": 2, "Hard": 0}
    assert [t.slug for t in totals.topics] == ["tree", "array"]  # zero-solved topics dropped
