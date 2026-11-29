"""Run the catalog sync from the terminal:  python -m app.scripts.sync_catalog

(Later this same function will run as a background job.)
"""

import time

from app.connectors.leetcode import LeetCodeClient
from app.db.session import SessionLocal
from app.services.catalog_sync import sync_catalog


def main() -> None:
    started = time.perf_counter()

    def show(done: int, total: int) -> None:
        print(f"\r  synced {done}/{total} problems", end="", flush=True)

    with LeetCodeClient() as client, SessionLocal() as db:
        result = sync_catalog(db, client, on_progress=show)

    seconds = time.perf_counter() - started
    print(
        f"\nDone in {seconds:.0f}s - fetched {result.fetched}, "
        f"created {result.created}, updated {result.updated}"
    )


if __name__ == "__main__":
    main()
