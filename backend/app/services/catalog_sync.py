"""Catalog sync: copy LeetCode's full problem list (with tags) into our database.

Safe to run again and again: existing problems are UPDATED, new ones are CREATED,
nothing is duplicated. This "update-or-insert" pattern is called an upsert.
"""

import time
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.leetcode import CatalogPage, CatalogProblem, TopicTag
from app.models import Platform, Problem, Tag


class CatalogSource(Protocol):
    """Anything with this method can feed the sync: the real client, or a fake in tests."""

    def get_catalog_page(self, skip: int = 0, limit: int = 100) -> CatalogPage: ...


@dataclass
class SyncResult:
    fetched: int = 0
    created: int = 0
    updated: int = 0


def get_or_create_leetcode(db: Session) -> Platform:
    platform = db.scalar(select(Platform).where(Platform.slug == "leetcode"))
    if platform is None:
        platform = Platform(slug="leetcode", name="LeetCode", base_url="https://leetcode.com")
        db.add(platform)
        db.flush()  # sends the INSERT now so platform.id is filled in
    return platform


def sync_catalog(
    db: Session,
    source: CatalogSource,
    *,
    page_size: int = 100,
    pause: float = 0.5,  # seconds between pages, to be polite to LeetCode
    on_progress=None,
) -> SyncResult:
    result = SyncResult()
    platform = get_or_create_leetcode(db)

    # Load all tags once into a dict {slug: Tag}, so we don't query the DB per problem.
    tags_by_slug: dict[str, Tag] = {t.slug: t for t in db.scalars(select(Tag))}

    skip, total = 0, None
    while total is None or skip < total:
        page = source.get_catalog_page(skip=skip, limit=page_size)
        total = page.total
        if not page.problems:
            break

        _upsert_page(db, platform, page.problems, tags_by_slug, result)
        db.commit()  # save after every page: if page 30 fails, pages 1-29 are kept

        skip += len(page.problems)
        if on_progress:
            on_progress(min(skip, total), total)
        if skip < total and pause:
            time.sleep(pause)

    return result


def _upsert_page(
    db: Session,
    platform: Platform,
    items: list[CatalogProblem],
    tags_by_slug: dict[str, Tag],
    result: SyncResult,
) -> None:
    # One query for the whole page: which of these slugs do we already have?
    slugs = [p.slug for p in items]
    existing = {
        p.slug: p
        for p in db.scalars(
            select(Problem).where(Problem.platform_id == platform.id, Problem.slug.in_(slugs))
        )
    }

    for item in items:
        problem = existing.get(item.slug)
        if problem is None:
            problem = Problem(platform_id=platform.id, slug=item.slug)
            db.add(problem)
            result.created += 1
        else:
            result.updated += 1

        problem.frontend_id = item.frontend_id
        problem.title = item.title
        problem.difficulty = item.difficulty
        problem.ac_rate = item.ac_rate
        problem.is_paid_only = item.is_paid_only
        problem.tags = [_get_or_create_tag(db, t, tags_by_slug) for t in item.topic_tags]
        result.fetched += 1


def _get_or_create_tag(db: Session, tag: TopicTag, tags_by_slug: dict[str, Tag]) -> Tag:
    found = tags_by_slug.get(tag.slug)
    if found is None:
        found = Tag(slug=tag.slug, name=tag.name)
        db.add(found)
        tags_by_slug[tag.slug] = found
    return found
