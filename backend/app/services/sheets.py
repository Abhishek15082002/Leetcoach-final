"""Load curated sheets (JSON files in app/data/sheets/) into the database.

Each file:  {"slug", "name", "kind", "description", "source", "source_url",
             "sections": [{"name": "Two Pointers", "problems": ["3sum", ...]}, ...]}

Re-running replaces a sheet's problem list, so editing a JSON file and re-seeding is safe.
"""

import json
from dataclasses import dataclass, field
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Problem, Sheet, SheetProblem

SHEETS_DIR = Path(__file__).resolve().parent.parent / "data" / "sheets"


@dataclass
class SeedResult:
    sheets: int = 0
    problems: int = 0
    missing: dict[str, list[str]] = field(default_factory=dict)  # sheet -> unknown slugs


def _slug_and_freq(item: str | dict) -> tuple[str, int | None]:
    """Famous sheets list plain slugs; company sheets list {"slug": ..., "freq": n}."""
    return (item, None) if isinstance(item, str) else (item["slug"], item.get("freq"))


def seed_sheet(db: Session, data: dict, result: SeedResult) -> None:
    slugs = [_slug_and_freq(item)[0] for sec in data["sections"] for item in sec["problems"]]
    ids = dict(db.execute(select(Problem.slug, Problem.id).where(Problem.slug.in_(slugs))).all())

    sheet = db.scalar(select(Sheet).where(Sheet.slug == data["slug"]))
    if sheet is None:
        sheet = Sheet(slug=data["slug"])
        db.add(sheet)
    sheet.name = data["name"]
    sheet.kind = data["kind"]
    sheet.description = data.get("description")
    sheet.source = data["source"]
    sheet.source_url = data.get("source_url")

    sheet.entries.clear()
    db.flush()  # delete old entries before re-adding (same primary keys)
    position, seen = 0, set()
    for section in data["sections"]:
        for item in section["problems"]:
            slug, freq = _slug_and_freq(item)
            if slug not in ids:
                result.missing.setdefault(data["slug"], []).append(slug)
                continue
            if ids[slug] in seen:  # a problem appears once per sheet
                continue
            seen.add(ids[slug])
            position += 1
            sheet.entries.append(
                SheetProblem(
                    problem_id=ids[slug], position=position, section=section["name"],
                    frequency=freq,
                )
            )
    result.sheets += 1
    result.problems += position


def seed_all(db: Session, directory: Path = SHEETS_DIR) -> SeedResult:
    result = SeedResult()
    for path in sorted(directory.glob("**/*.json")):  # famous sheets + companies/
        seed_sheet(db, json.loads(path.read_text(encoding="utf-8")), result)
    db.commit()
    return result


def famous_problem_ids(db: Session) -> set[int]:
    """Problems on any famous sheet = "classics" (the recommender gives them a boost)."""
    return set(
        db.scalars(
            select(SheetProblem.problem_id).join(Sheet).where(Sheet.kind == "famous")
        )
    )
