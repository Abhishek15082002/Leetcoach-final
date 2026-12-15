"""Database models. Import everything here so Alembic sees all tables."""

from datetime import datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.session import Base

problem_tags = Table(
    "problem_tags",
    Base.metadata,
    Column("problem_id", ForeignKey("problems.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True),
)


class Platform(Base):
    """A judge (LeetCode now; Codeforces etc. later)."""

    __tablename__ = "platforms"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(50), unique=True)  # e.g. "leetcode"
    name: Mapped[str] = mapped_column(String(100))
    base_url: Mapped[str | None] = mapped_column(String(255))


class Tag(Base):
    __tablename__ = "tags"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)  # e.g. "heap-priority-queue"
    name: Mapped[str] = mapped_column(String(100))  # e.g. "Heap (Priority Queue)"

    problems: Mapped[list["Problem"]] = relationship(secondary=problem_tags, back_populates="tags")


class Problem(Base):
    """Full problem catalog, synced once and refreshed periodically."""

    __tablename__ = "problems"
    __table_args__ = (UniqueConstraint("platform_id", "slug"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    platform_id: Mapped[int] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"))
    slug: Mapped[str] = mapped_column(String(255))
    frontend_id: Mapped[str | None] = mapped_column(String(20))
    title: Mapped[str] = mapped_column(String(255))
    difficulty: Mapped[str | None] = mapped_column(String(20))
    ac_rate: Mapped[float | None] = mapped_column(Float)
    is_paid_only: Mapped[bool] = mapped_column(Boolean, default=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    tags: Mapped[list[Tag]] = relationship(secondary=problem_tags, back_populates="problems")


class Profile(Base):
    """A user's handle on a platform. (App login accounts come in a later step.)"""

    __tablename__ = "profiles"
    __table_args__ = (UniqueConstraint("platform_id", "username"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    platform_id: Mapped[int] = mapped_column(ForeignKey("platforms.id", ondelete="CASCADE"))
    username: Mapped[str] = mapped_column(String(100))
    # "public" = only the last ~20 accepted solves; "full" = complete history incl. wrong attempts
    history_mode: Mapped[str] = mapped_column(String(10), default="public", server_default="public")
    last_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # Everything older than this moment is stored. None = the whole history was never read.
    full_synced_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Submission(Base):
    """Every attempt — accepted AND wrong — so we can measure true mastery and mistakes."""

    __tablename__ = "submissions"
    __table_args__ = (
        UniqueConstraint("profile_id", "external_id", name="uq_submissions_profile_external"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(30))  # LeetCode's own submission id
    status: Mapped[str] = mapped_column(String(30))  # "Accepted", "Wrong Answer", ...
    language: Mapped[str | None] = mapped_column(String(50))
    submitted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class Recommendation(Base):
    """Every problem we recommended, and whether it got solved. This is the training data
    for the step-10 ML model: label = "solved within 7 days of being recommended"."""

    __tablename__ = "recommendations"
    __table_args__ = (Index("ix_recommendations_profile_problem", "profile_id", "problem_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(ForeignKey("profiles.id", ondelete="CASCADE"))
    problem_id: Mapped[int] = mapped_column(ForeignKey("problems.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(20))  # weak-topic, challenge, ...
    focus_tag: Mapped[str] = mapped_column(String(100))
    score: Mapped[float] = mapped_column(Float)
    # Snapshot of the inputs (fit, need, bridge) -> features for the ML model later.
    features: Mapped[dict] = mapped_column(JSON, default=dict)
    recommended_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    solved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class LeetCodeCredential(Base):
    """A user's LeetCode cookies, ENCRYPTED (see app/core/crypto.py). One per profile.
    Only ever stored after we verified the cookies belong to this profile's username."""

    __tablename__ = "leetcode_credentials"

    id: Mapped[int] = mapped_column(primary_key=True)
    profile_id: Mapped[int] = mapped_column(
        ForeignKey("profiles.id", ondelete="CASCADE"), unique=True
    )
    # Text, not String(n): session cookies grow, and encrypting adds a third on top.
    session_encrypted: Mapped[str] = mapped_column(Text)
    csrf_encrypted: Mapped[str] = mapped_column(Text)
    verified_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    expired: Mapped[bool] = mapped_column(Boolean, default=False)  # LeetCode logged them out


class Sheet(Base):
    """A curated problem list: a famous sheet (Blind 75...) or a company's list."""

    __tablename__ = "sheets"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(100), unique=True)
    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[str] = mapped_column(String(20))  # "famous" | "company"
    description: Mapped[str | None] = mapped_column(String(500))
    source: Mapped[str] = mapped_column(String(200))  # always credit where a list came from
    source_url: Mapped[str | None] = mapped_column(String(500))

    entries: Mapped[list["SheetProblem"]] = relationship(
        back_populates="sheet", cascade="all, delete-orphan", order_by="SheetProblem.position"
    )


class SheetProblem(Base):
    __tablename__ = "sheet_problems"

    sheet_id: Mapped[int] = mapped_column(
        ForeignKey("sheets.id", ondelete="CASCADE"), primary_key=True
    )
    problem_id: Mapped[int] = mapped_column(
        ForeignKey("problems.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int]  # order the sheet's author intended
    section: Mapped[str | None] = mapped_column(String(100))  # "Two Pointers", "Week 3"...
    frequency: Mapped[int | None]  # company sheets: how often it was asked

    sheet: Mapped[Sheet] = relationship(back_populates="entries")
    problem: Mapped[Problem] = relationship()


__all__ = [
    "Base", "Platform", "Tag", "Problem", "Profile", "Submission", "Recommendation",
    "LeetCodeCredential", "Sheet", "SheetProblem", "problem_tags",
]  # fmt: skip
