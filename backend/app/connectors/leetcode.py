"""LeetCode GraphQL client.

The only module that talks to LeetCode. Everything else (catalog sync, user sync,
mastery) calls these methods and gets back typed Pydantic objects, never raw JSON.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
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


class SubmissionRecord(BaseModel):
    """One submission attempt (accepted OR wrong). LeetCode sends id/timestamp as strings."""

    model_config = ConfigDict(populate_by_name=True)

    id: str
    slug: str = Field(alias="titleSlug")
    timestamp: int  # seconds since 1970 (Unix time)
    status: str = Field(default="Accepted", alias="statusDisplay")  # "Wrong Answer", "TLE"...
    lang: str | None = None

    @property
    def submitted_at(self) -> datetime:
        return datetime.fromtimestamp(self.timestamp, tz=UTC)


class SubmissionPage(BaseModel):
    submissions: list[SubmissionRecord]
    has_next: bool
    last_key: str | None


class ContestEntry(BaseModel):
    title: str
    start_time: datetime
    rating: float
    ranking: int
    problems_solved: int
    total_problems: int


class ContestInfo(BaseModel):
    attended: int
    rating: float
    global_ranking: int | None
    total_participants: int | None
    top_percentage: float | None  # 0.9 = top 0.9%
    badge: str | None  # "Knight", "Guardian" or None
    history: list[ContestEntry]


class TopicCount(BaseModel):
    slug: str
    name: str
    solved: int


class PublicTotals(BaseModel):
    """How MANY problems someone solved. Public even when the list of solves is hidden."""

    solved: int
    by_difficulty: dict[str, int]
    topics: list[TopicCount]


@dataclass(frozen=True)
class Credentials:
    """A user's LeetCode browser cookies. Lets us read their FULL private history."""

    session: str  # LEETCODE_SESSION cookie
    csrf_token: str  # csrftoken cookie

    def headers(self) -> dict[str, str]:
        return {
            "Cookie": f"LEETCODE_SESSION={self.session}; csrftoken={self.csrf_token}",
            "x-csrftoken": self.csrf_token,
        }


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

PUBLIC_TOTALS_QUERY = """
query publicTotals($username: String!) {
  matchedUser(username: $username) {
    submitStatsGlobal { acSubmissionNum { difficulty count } }
    tagProblemCounts {
      fundamental { tagName tagSlug problemsSolved }
      intermediate { tagName tagSlug problemsSolved }
      advanced { tagName tagSlug problemsSolved }
    }
  }
}
"""

RECENT_AC_QUERY = """
query recentAc($username: String!, $limit: Int!) {
  recentAcSubmissionList(username: $username, limit: $limit) { id titleSlug timestamp }
}
"""

WHO_AM_I_QUERY = """
query whoAmI { userStatus { username isSignedIn } }
"""

CONTEST_QUERY = """
query contest($username: String!) {
  userContestRanking(username: $username) {
    attendedContestsCount rating globalRanking totalParticipants topPercentage badge { name }
  }
  userContestRankingHistory(username: $username) {
    attended rating ranking problemsSolved totalProblems contest { title startTime }
  }
}
"""

# Needs cookies. Returns ALL statuses (Accepted, Wrong Answer, TLE...), newest first.
SUBMISSION_LIST_QUERY = """
query submissions($offset: Int!, $limit: Int!, $lastKey: String) {
  submissionList(offset: $offset, limit: $limit, lastKey: $lastKey, questionSlug: "") {
    lastKey
    hasNext
    submissions { id titleSlug timestamp statusDisplay lang }
  }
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

    def _query(
        self,
        query: str,
        variables: dict[str, Any],
        credentials: Credentials | None = None,
    ) -> dict[str, Any]:
        """Send one GraphQL request (with retries) and return its `data` part.
        Every failure comes out as a LeetCodeError with a message people can understand."""
        headers = credentials.headers() if credentials else None
        try:
            for attempt in self._retrying:
                with attempt:
                    response = self._http.post(
                        GRAPHQL_URL, json={"query": query, "variables": variables}, headers=headers
                    )
                    if response.status_code in RETRYABLE_STATUS:
                        raise RetryableHTTPError(f"HTTP {response.status_code}")
        except RetryableHTTPError as e:
            raise LeetCodeError(f"LeetCode is busy ({e}). Try again in a few minutes.") from e
        except httpx.TransportError as e:
            raise LeetCodeError("Can't reach LeetCode. Check your internet connection.") from e
        if response.is_error:  # other 4xx -> asking again won't help
            raise LeetCodeError(f"LeetCode refused the request (HTTP {response.status_code}).")
        try:
            body = response.json()
        except ValueError as e:
            raise LeetCodeError("LeetCode sent an answer we can't read. Try again later.") from e
        if body.get("errors"):
            raise LeetCodeError(body["errors"][0].get("message", "unknown GraphQL error"))
        return body["data"]

    # ---------- Public methods ----------

    def get_catalog_page(self, skip: int = 0, limit: int = 100) -> CatalogPage:
        data = self._query(CATALOG_QUERY, {"skip": skip, "limit": limit})["questionList"]
        return CatalogPage(total=data["totalNum"], problems=data["data"])

    def find_username(self, username: str) -> str | None:
        """The name exactly as LeetCode spells it ("rahul" -> "Rahul"), or None if unknown."""
        try:
            data = self._query(USER_EXISTS_QUERY, {"username": username})
        except LeetCodeError as e:
            # Real LeetCode answers an unknown user with an ERROR, not an empty result.
            if "does not exist" in str(e).lower():
                return None
            raise
        return data["matchedUser"]["username"] if data["matchedUser"] else None

    def get_recent_accepted(self, username: str, limit: int = 20) -> list[SubmissionRecord]:
        """Public: anyone's last ~20 ACCEPTED solves (LeetCode caps it at about 20)."""
        data = self._query(RECENT_AC_QUERY, {"username": username, "limit": limit})
        return [SubmissionRecord(**s) for s in data["recentAcSubmissionList"] or []]

    def get_public_totals(self, username: str) -> PublicTotals:
        """Public: solved counts overall, by difficulty and by topic."""
        user = self._query(PUBLIC_TOTALS_QUERY, {"username": username})["matchedUser"]
        if user is None:
            raise LeetCodeError("That user does not exist.")
        counts = {c["difficulty"]: c["count"] for c in user["submitStatsGlobal"]["acSubmissionNum"]}
        groups = user["tagProblemCounts"] or {}
        topics = [
            TopicCount(slug=t["tagSlug"], name=t["tagName"], solved=t["problemsSolved"])
            for group in groups.values() for t in group or [] if t["problemsSolved"]
        ]
        return PublicTotals(
            solved=counts.pop("All", 0), by_difficulty=counts,
            topics=sorted(topics, key=lambda t: -t.solved),
        )

    def get_signed_in_username(self, credentials: Credentials) -> str | None:
        """Who do these cookies belong to? None if they're expired/invalid."""
        status = self._query(WHO_AM_I_QUERY, {}, credentials)["userStatus"]
        return status["username"] if status and status["isSignedIn"] else None

    def get_submission_page(
        self, credentials: Credentials, offset: int = 0, last_key: str | None = None
    ) -> SubmissionPage:
        """Private: one page (20) of the cookie owner's full history, all statuses."""
        variables = {"offset": offset, "limit": 20, "lastKey": last_key}
        data = self._query(SUBMISSION_LIST_QUERY, variables, credentials)["submissionList"]
        if data is None:
            raise LeetCodeError("LeetCode stopped sharing your history. Connect again.")
        return SubmissionPage(
            submissions=data["submissions"], has_next=data["hasNext"], last_key=data["lastKey"]
        )

    def get_contest_info(self, username: str) -> ContestInfo | None:
        """Public contest rating + history. None if the user never entered a contest."""
        data = self._query(CONTEST_QUERY, {"username": username})
        ranking = data.get("userContestRanking")
        if not ranking or not ranking.get("attendedContestsCount"):
            return None
        history = [
            ContestEntry(
                title=h["contest"]["title"],
                start_time=datetime.fromtimestamp(h["contest"]["startTime"], tz=UTC),
                rating=h["rating"],
                ranking=h["ranking"],
                problems_solved=h["problemsSolved"],
                total_problems=h["totalProblems"],
            )
            for h in data.get("userContestRankingHistory") or []
            if h["attended"]
        ]
        return ContestInfo(
            attended=ranking["attendedContestsCount"],
            rating=ranking["rating"],
            global_ranking=ranking.get("globalRanking"),
            total_participants=ranking.get("totalParticipants"),
            top_percentage=ranking.get("topPercentage"),
            badge=(ranking.get("badge") or {}).get("name"),
            history=history,
        )
