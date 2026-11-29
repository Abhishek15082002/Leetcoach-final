"""Load app/data/sheets/*.json into the database:  python -m app.scripts.seed_sheets

Run the catalog sync first, so the problems exist.
"""

from app.db.session import SessionLocal
from app.services.sheets import seed_all


def main() -> None:
    with SessionLocal() as db:
        result = seed_all(db)
    print(f"Seeded {result.sheets} sheets with {result.problems} problems.")
    for sheet, slugs in result.missing.items():
        print(f"  {sheet}: {len(slugs)} not in catalog (run sync_catalog?): {', '.join(slugs)}")


if __name__ == "__main__":
    main()
