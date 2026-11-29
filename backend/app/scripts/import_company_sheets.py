"""Convert the MIT-licensed company dataset into our sheet JSON files.

    git clone --depth 1 https://github.com/hxu296/leetcode-company-wise-problems-2022 <dir>
    python -m app.scripts.import_company_sheets <dir>
    python -m app.scripts.seed_sheets

Writes app/data/sheets/companies/<company>.json, plus the dataset's LICENSE next to them
(the MIT license requires keeping the copyright notice with the data).
"""

import csv
import json
import re
import shutil
import sys
from pathlib import Path

from app.services.sheets import SHEETS_DIR

OUT_DIR = SHEETS_DIR / "companies"
SOURCE = "hxu296/leetcode-company-wise-problems-2022 (MIT License)"
SOURCE_URL = "https://github.com/hxu296/leetcode-company-wise-problems-2022"
LINK = re.compile(r"leetcode\.com/problems/([a-z0-9-]+)")

# LeetCode renamed these problems after the dataset was made (May 2022): old -> current slug.
RENAMED = {
    "add-and-search-word-data-structure-design": "design-add-and-search-words-data-structure",
    "implement-strstr": "find-the-index-of-the-first-occurrence-in-a-string",
    "coin-change-2": "coin-change-ii",
    "increasing-subsequences": "non-decreasing-subsequences",
    "friend-circles": "number-of-provinces",
    "bulb-switcher-iii": "number-of-times-binary-string-is-prefix-aligned",
    "play-with-chips": "minimum-cost-to-move-chips-to-the-same-position",
    "minimum-number-of-buckets-required-to-collect-rainwater-from-houses":
        "minimum-number-of-food-buckets-to-feed-the-hamsters",
    "make-two-arrays-equal-by-reversing-sub-arrays": "make-two-arrays-equal-by-reversing-subarrays",
    "array-partition-i": "array-partition",
}


def slugify(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")


def convert(csv_path: Path) -> dict | None:
    company = csv_path.stem
    rows = []
    with csv_path.open(encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            match = LINK.search(row.get("problem_link", ""))
            if not match:
                continue
            try:
                freq = int(row.get("num_occur") or 0)
            except ValueError:
                freq = 0
            slug = RENAMED.get(match.group(1), match.group(1))
            rows.append({"slug": slug, "freq": freq})
    if not rows:
        return None
    rows.sort(key=lambda r: -r["freq"])  # most frequently asked first
    return {
        "slug": f"company-{slugify(company)}",
        "name": company,
        "kind": "company",
        "description": f"Problems reported as asked at {company} "
        "(community data, as of May 2022).",
        "source": SOURCE,
        "source_url": SOURCE_URL,
        "sections": [{"name": "Most asked first", "problems": rows}],
    }


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit("usage: python -m app.scripts.import_company_sheets <dataset-dir>")
    dataset = Path(sys.argv[1])
    companies = sorted((dataset / "companies").glob("*.csv"))
    if not companies or not (dataset / "LICENSE").exists():
        sys.exit(f"{dataset} doesn't look like the dataset (need companies/*.csv and LICENSE)")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    written = 0
    for path in companies:
        sheet = convert(path)
        if sheet:
            (OUT_DIR / f"{sheet['slug']}.json").write_text(
                json.dumps(sheet, ensure_ascii=False, separators=(",", ":")), encoding="utf-8"
            )
            written += 1
    shutil.copyfile(dataset / "LICENSE", OUT_DIR / "LICENSE-hxu296.txt")
    print(f"Wrote {written} company sheets to {OUT_DIR}")


if __name__ == "__main__":
    main()
