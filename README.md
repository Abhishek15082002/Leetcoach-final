# LeetCoach v2

[![CI](https://github.com/Abhishek15082002/Leetcoach-final/actions/workflows/ci.yml/badge.svg)](https://github.com/Abhishek15082002/Leetcoach-final/actions/workflows/ci.yml)

AI-powered competitive programming coach: analyzes a LeetCode user's history, finds weak topics, and recommends what to solve next.

![LeetCoach landing page](docs/landing.png)

A rebuild of [LeetCoach v1](https://github.com/Abhishek15082002/leetcoach) on a production-style stack.

## Stack

- **Backend:** FastAPI · SQLAlchemy 2.0 · Alembic · httpx
- **Database:** PostgreSQL (SQLite for tests) · Redis + RQ for background syncs
- **Frontend:** HTML, CSS and JavaScript modules, no build step and no npm
- **Planned:** LightGBM ranking, Claude-powered coaching

## Features

**Must have**
- 🎯 **Recommendations** — "Today's plan" (mixed across weak / rusty / new topics) and "Pick a topic", each with a reason
- 📋 **Sheets** — famous lists (Blind 75, Grind 75, NeetCode 150, Striver SDE) and **company-wise** lists, with progress
- 🔥 **Heatmap & streaks** — daily solve calendar, current/longest streak, weekly goals

**Should have**
- 🗓️ **Prep plan with a deadline** — "Amazon interview in 30 days, 3/day" → day-by-day plan that adapts
- 🔁 **Spaced-repetition revision** — re-solve reminders at 3 / 7 / 21 days
- 🏆 **Contest tracker** — rating history, percentile, weak topics in contests

**AI**
- 💡 **Progressive hints** (nudge → approach → pseudo-code, no spoilers) and **"why this problem?"** explanations

**What makes LeetCoach different**
- 🧩 **Mystery Mode + pattern tags** — tags hidden; name the pattern before solving. ~30 precise AI-labelled patterns (e.g. "variable sliding window", "BFS on grid") instead of broad topics. Tracks pattern-recognition accuracy.
- 📊 **True mastery score** — measured from *how* you solve (first-try accepts, wrong attempts, time to accept, re-solves), not just how many
- 🎯 **Interview readiness score** — per company: ready / needs work / weak by topic, plus an estimated "ready by" date at your pace
- 📝 **Mistake journal** — AI finds recurring mistakes in your wrong submissions (e.g. "TLE on graphs: list.pop(0) as a queue")

**Later:** friends & leaderboards, Codeforces, AI code review, mock interviews

## Roadmap

- [x] **Step 1** — Backend skeleton, schema, migrations, health check
- [x] **Step 2** — Data: Docker · LeetCode client · catalog sync · user sync (all attempts, incl. wrong) · background jobs (RQ)
- [x] **Step 3** — Analytics API: topic mastery, **true mastery score**, heatmap, streaks
- [x] **Step 4** — Recommender v1 (rules): Today's plan + Pick a topic, with reasons; log outcomes for ML
- [x] **Step 5** — Sheets: famous (Blind 75, Grind 75, NeetCode 150) + 187 company-wise sheets, with per-user progress
- [x] **Step 6** — Website at http://127.0.0.1:8000: landing page, Today, Topics, Sheets, Companies, Contests, Account
- [x] **Step 7** — Connect LeetCode: cookies verified, stored encrypted (Fernet), full-history sync · app login accounts later, when deployed for many users
- [x] **Step 8** — Prep plan with deadline · spaced-repetition revision · contest tracker · **readiness score**
- [ ] **Step 9** — AI: pattern tags for the catalog · **Mystery Mode** · hints + "why this problem?" · **mistake journal** (Claude API)
- [ ] **Step 10** — CI ✅ · Recommender v2 (LightGBM trained on real outcomes) · deployment

## Run the backend locally

**Easiest (Windows):** double-click **`start-api.bat`**. It starts Docker, then opens **http://127.0.0.1:8000** in your browser. Keep its window open while you use LeetCoach. Developers: the API explorer is at http://127.0.0.1:8000/docs.

**Or type it** (PowerShell, inside the project folder):

```powershell
docker compose up -d --build                      # Postgres + Redis + background worker
cd backend
.venv\Scripts\python -m uvicorn app.main:app --reload   # API -> http://127.0.0.1:8000/docs
.venv\Scripts\python -m pytest                          # run tests
```

We call `.venv\Scripts\python` directly instead of "activating" the venv, because Windows
blocks the activate script by default ("running scripts is disabled on this system").

**First time on a new PC** (once):

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
copy .env.example .env
.venv\Scripts\python -m alembic upgrade head          # create tables
.venv\Scripts\python -m app.scripts.sync_catalog      # download all problems (~1 min)
.venv\Scripts\python -m app.scripts.seed_sheets       # load Blind 75, company sheets...
```

### Background syncs

Syncs run as **RQ jobs** in the `worker` container (RQ needs Linux, so the worker lives in Docker; the API can run on Windows). The API answers instantly with a job id:

```bash
curl -X POST localhost:8000/sync/catalog          # -> {"job_id": "catalog-sync"}
curl -X POST localhost:8000/sync/users/<username> # -> {"job_id": "user-sync-<username>"}
curl localhost:8000/jobs/catalog-sync             # -> status, progress, result / error
```

The worker always runs your current code. Rebuild it only when `pyproject.toml` changes: `docker compose up -d --build worker`.
Logs: `docker compose logs -f worker`.

## Project layout

```
backend/
  app/
    main.py            FastAPI app
    core/config.py     settings from .env
    db/session.py      engine, session, Base
    models/            Platform, Tag, Problem, Profile, Submission
    api/routes/        HTTP endpoints (health, sync, jobs, users)
    connectors/        LeetCode GraphQL client
    services/          catalog sync, user sync
    analytics/         true mastery, heatmap, streaks (pure functions)
    recommender/       rules engine, loader, outcome logging
    data/sheets/       curated sheet lists (JSON) -> python -m app.scripts.seed_sheets
    static/            the website: index.html, css/, js/ (js/app.js first, one file per page in js/pages/)
    jobs/              RQ queue + job functions (run by the worker)
    scripts/           terminal commands (sync_catalog, sync_user)
  alembic/             database migrations
  tests/
```

## Data sources & credits

- Problem data comes from LeetCode's public GraphQL API. LeetCoach is not affiliated with LeetCode.
- **Blind 75** — curated by Yangshun Tay ([original post](https://www.teamblind.com/post/New-Year-Gift---Curated-List-of-Top-75-LeetCode-Questions-to-Save-Your-Time-OaM1orEU), 2018)
- **Grind 75** — by Yangshun Tay, [Tech Interview Handbook](https://www.techinterviewhandbook.org/grind75)
- **NeetCode 150** — by [NeetCode](https://neetcode.io/practice)

- **Company-wise lists** — [hxu296/leetcode-company-wise-problems-2022](https://github.com/hxu296/leetcode-company-wise-problems-2022), MIT License © 2022 Huan Xu (notice kept in `backend/app/data/sheets/companies/LICENSE-hxu296.txt`). Community data as of May 2022; renamed problems are mapped to current slugs.

- **Barlow fonts** — by The Barlow Project Authors, SIL Open Font License (`backend/app/static/fonts/OFL.txt`)

These sheets are lists of problem names, linked back to LeetCode; all credit for choosing them goes to their authors.

