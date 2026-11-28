"""Tests for the LeetCode client. They never touch the internet: a fake transport
answers instead of LeetCode, so tests are fast and always give the same result."""

import httpx
import pytest

from app.connectors.leetcode import LeetCodeClient, LeetCodeError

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
