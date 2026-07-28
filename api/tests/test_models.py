from sqlalchemy import select

from app.config import settings
from app.models import LibraryEntry


def test_library_entry_round_trip(session):
    entry = LibraryEntry(
        source="master_md",
        source_ref="master.md#lattice",
        title="Lattice",
        content="Multi-agent orchestration project.",
        verified=True,
        embedding=[0.1] * settings.embed_dim,
    )
    session.add(entry)
    session.commit()
    row = session.execute(select(LibraryEntry)).scalar_one()
    assert row.verified is True
    assert len(row.embedding) == settings.embed_dim


def test_verified_defaults_to_false(session):
    entry = LibraryEntry(
        source="github_repo",
        source_ref="o/r/README.md#intro",
        title="intro",
        content="Repo readme.",
        embedding=[0.0] * settings.embed_dim,
    )
    session.add(entry)
    session.commit()
    assert entry.verified is False
