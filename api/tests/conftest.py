import os

os.environ.setdefault("FAKE_EMBEDDINGS", "1")

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

from app.config import settings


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
                "TRUNCATE edits, memories, library_entries, drafts, resume_versions, events, jobs "
                "RESTART IDENTITY CASCADE"
            )
        )
        s.commit()
        yield s
        s.rollback()
