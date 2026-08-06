import os

os.environ.setdefault("FAKE_EMBEDDINGS", "1")

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.config import settings
from app.db import get_session, get_session_factory
from app.main import create_app
from app.queue import get_redis


@pytest.fixture(scope="session")
def anyio_backend():
    return "asyncio"


@pytest.fixture(scope="session")
def test_engine():
    admin = create_engine(settings.database_url, isolation_level="AUTOCOMMIT")
    dbname = settings.test_database_url.rsplit("/", 1)[-1]
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": dbname}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{dbname}"'))
    admin.dispose()
    cfg = Config("alembic.ini")
    cfg.set_main_option("sqlalchemy.url", settings.test_database_url)
    command.upgrade(cfg, "head")
    engine = create_engine(settings.test_database_url)
    yield engine
    engine.dispose()


@pytest.fixture()
def session(test_engine):
    maker = sessionmaker(bind=test_engine)
    with maker() as s:
        s.execute(
            text(
                "TRUNCATE edits, memories, library_entries, drafts, resume_versions, events, "
                "profile_facts, jobs "
                "RESTART IDENTITY CASCADE"
            )
        )
        s.commit()
        yield s
        s.rollback()


class FakeRedis:
    def __init__(self):
        self.pushed = []
        self.lists = {}

    def ping(self):
        """Readiness calls this. A real Redis raises on a dead connection, so a stub returns True."""
        return True

    def lpush(self, key, value):
        self.pushed.append((key, value))
        self.lists.setdefault(key, []).insert(0, value)

    def blmove(
        self,
        source,
        destination,
        timeout=0,
        src="LEFT",
        dest="RIGHT",
    ):
        items = self.lists.get(source) or []
        if not items:
            return None
        value = items.pop() if src == "RIGHT" else items.pop(0)
        target = self.lists.setdefault(destination, [])
        target.append(value) if dest == "RIGHT" else target.insert(0, value)
        return value

    def lrem(self, key, count, value):
        items = self.lists.get(key) or []
        if value not in items:
            return 0
        items.remove(value)
        return 1


@pytest.fixture()
def client(session, test_engine):
    fake_redis = FakeRedis()
    test_app = create_app()
    test_app.dependency_overrides[get_session] = lambda: session
    test_app.dependency_overrides[get_redis] = lambda: fake_redis
    # The SSE generator opens its own sessions; point them at the test database.
    test_app.dependency_overrides[get_session_factory] = lambda: sessionmaker(
        bind=test_engine
    )
    with TestClient(test_app, base_url="http://localhost:8000") as test_client:
        test_client.fake_redis = fake_redis
        yield test_client
    test_app.dependency_overrides.clear()
