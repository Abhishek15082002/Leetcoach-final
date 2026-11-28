# LeetCoach v2

AI-powered competitive programming coach: analyzes a LeetCode user's history, finds weak topics, and recommends what to solve next.

A rebuild of [LeetCoach v1](https://github.com/Abhishek15082002/leetcoach) on a production-style stack.

## Stack

- **Backend:** FastAPI · SQLAlchemy 2.0 · Alembic · httpx
- **Database:** PostgreSQL (SQLite for local dev)
- **Planned:** Celery + Redis (background sync), Next.js dashboard, LightGBM ranking, Claude-powered coaching

## Roadmap

- [x] **Step 1** — Backend skeleton, schema, migrations, health check
- [ ] **Step 2** — Problem catalog sync + user sync (background jobs)
- [ ] **Step 3** — Mastery & analytics API + Next.js dashboard
- [ ] **Step 4** — Auth + encrypted per-user LeetCode cookies
- [ ] **Step 5** — Recommender (heuristic → LightGBM ranking)
- [ ] **Step 6** — AI coach, Docker, CI, deployment

## Run the backend locally

```bash
docker compose up -d            # start Postgres + Redis (needs Docker Desktop running)
cd backend
python -m venv .venv
.venv\Scripts\activate          # Windows  (macOS/Linux: source .venv/bin/activate)
pip install -e ".[dev]"
copy .env.example .env          # macOS/Linux: cp
alembic upgrade head            # create tables
uvicorn app.main:app --reload   # http://127.0.0.1:8000/docs
pytest                          # run tests
```

## Project layout

```
backend/
  app/
    main.py            FastAPI app
    core/config.py     settings from .env
    db/session.py      engine, session, Base
    models/            Platform, Tag, Problem, Profile, Submission
    api/routes/        HTTP endpoints
  alembic/             database migrations
  tests/
```
