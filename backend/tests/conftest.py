"""Shared test setup. Tests never need Docker or the real database.

`db`     -> a fresh, empty in-memory SQLite database for each test.
`client` -> a FastAPI TestClient whose endpoints use that same test database.
"""

from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.db.session import get_db
from app.main import app
from app.models import Base


@pytest.fixture
def db() -> Iterator[Session]:
    engine = create_engine(
        "sqlite://",  # in-memory: created per test, gone afterwards
        connect_args={"check_same_thread": False},  # TestClient calls from another thread
        poolclass=StaticPool,  # one shared connection, so every caller sees the same DB
    )
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


@pytest.fixture
def client(db: Session) -> Iterator[TestClient]:
    # Swap the real get_db for one that hands out the test session.
    app.dependency_overrides[get_db] = lambda: db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture(autouse=True)
def _fresh_catalog_cache() -> Iterator[None]:
    """The recommender caches the catalog in memory; each test must start clean."""
    import app.recommender.loader as loader

    loader._catalog_cache = None
    yield
    loader._catalog_cache = None


@pytest.fixture(autouse=True)
def _test_encryption_key() -> Iterator[None]:
    """Tests use a throwaway key, never the real one from backend/.env."""
    from cryptography.fernet import Fernet

    from app.core import crypto
    from app.core.config import get_settings

    settings = get_settings()
    original = settings.encryption_key
    settings.encryption_key = Fernet.generate_key().decode()
    crypto._fernet.cache_clear()
    yield
    settings.encryption_key = original
    crypto._fernet.cache_clear()
