"""LeetCode GraphQL client.

The only module that talks to LeetCode. Everything else (catalog sync, user sync,
mastery) calls these methods and gets back typed Pydantic objects, never raw JSON.
"""

from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field
from tenacity import (
    Retrying,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

GRAPHQL_URL = "https://leetcode.com/graphql"

# HTTP status codes worth retrying: rate-limited (429) or LeetCode-side failures (5xx).
RETRYABLE_STATUS = {429, 500, 502, 503, 504}


class LeetCodeError(Exception):
    """LeetCode answered, but with an error we can't recover from."""


class RetryableHTTPError(Exception):
    """Temporary failure (429/5xx) — safe to try again."""


# ---------- Response models: what we get back, with types ----------

class TopicTag(BaseModel):
    name: str
    slug: str


class CatalogProblem(BaseModel):
    """One problem from LeetCode's problem list. Aliases map LeetCode's camelCase names."""

    model_config = ConfigDict(populate_by_name=True)

    frontend_id: str = Field(alias="questionFrontendId")
    title: str
    slug: str = Field(alias="titleSlug")
    difficulty: str
    ac_rate: float = Field(alias="acRate")
    is_paid_only: bool = Field(alias="isPaidOnly")
    topic_tags: list[TopicTag] = Field(alias="topicTags")


class CatalogPage(BaseModel):
    total: int
    problems: list[CatalogProblem]


# ---------- GraphQL queries ----------

CATALOG_QUERY = """
query problemList($skip: Int!, $limit: Int!) {
  questionList(categorySlug: "", skip: $skip, limit: $limit, filters: {}) {
    totalNum
    data {
      questionFrontendId
      title
      titleSlug
      difficulty
      acRate
      isPaidOnly
      topicTags { name slug }
    }
  }
}
"""

USER_EXISTS_QUERY = """
query userExists($username: String!) {
  matchedUser(username: $username) { username }
}
"""


# ---------- The client ----------

class LeetCodeClient:
    def __init__(
        self,
        *,
        timeout: float = 15.0,
        max_attempts: int = 4,
        backoff: float = 1.0,
        transport: httpx.BaseTransport | None = None,  # tests swap in a fake transport
    ) -> None:
        self._http = httpx.Client(
            timeout=timeout,
            transport=transport,
            headers={
                "Content-Type": "application/json",
                "Referer": "https://leetcode.com",
                "User-Agent": "Mozilla/5.0 (compatible; leetcoach/0.1)",
            },
        )
        # Retry temporary problems with growing waits: 1s, 2s, 4s ... (times `backoff`)
        self._retrying = Retrying(
            retry=retry_if_exception_type((httpx.TransportError, RetryableHTTPError)),
            stop=stop_after_attempt(max_attempts),
            wait=wait_exponential(multiplier=backoff, max=30),
            reraise=True,
        )

    # Lets you write: `with LeetCodeClient() as lc: ...` and the connection closes itself.
    def __enter__(self) -> "LeetCodeClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def close(self) -> None:
        self._http.close()

    def _query(self, query: str, variables: dict[str, Any]) -> dict[str, Any]:
        """Send one GraphQL request (with retries) and return its `data` part."""
        for attempt in self._retrying:
            with attempt:
                response = self._http.post(
                    GRAPHQL_URL, json={"query": query, "variables": variables}
                )
                if response.status_code in RETRYABLE_STATUS:
                    raise RetryableHTTPError(f"HTTP {response.status_code}")
                response.raise_for_status()  # other 4xx -> fail immediately
                body = response.json()
        if body.get("errors"):
            raise LeetCodeError(body["errors"][0].get("message", "unknown GraphQL error"))
        return body["data"]

    # ---------- Public methods ----------

    def get_catalog_page(self, skip: int = 0, limit: int = 100) -> CatalogPage:
        data = self._query(CATALOG_QUERY, {"skip": skip, "limit": limit})["questionList"]
        return CatalogPage(total=data["totalNum"], problems=data["data"])

    def username_exists(self, username: str) -> bool:
        data = self._query(USER_EXISTS_QUERY, {"username": username})
        return data["matchedUser"] is not None
