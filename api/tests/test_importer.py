from pathlib import Path

from sqlalchemy import select

from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import import_master, sync_chunks
from app.models import LibraryEntry

FIXTURE = Path(__file__).parent / "fixtures" / "master_sample.md"


def test_import_master_marks_verified(session):
    stats = import_master(session, FakeEmbedder(), FIXTURE)
    assert stats.imported == 2
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert {r.source for r in rows} == {"master_md"}
    assert all(r.verified for r in rows)


def test_reimport_is_idempotent(session):
    import_master(session, FakeEmbedder(), FIXTURE)
    stats = import_master(session, FakeEmbedder(), FIXTURE)
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert len(rows) == 2
    assert stats.deleted == 0


def test_sync_prefix_underscore_is_literal(session):
    other = [Chunk("Other", "## Other\nBody of the other repo doc.", "myXrepo/doc.md#other")]
    sync_chunks(session, FakeEmbedder(), other, source="github_repo", verified=False, ref_prefix="myXrepo/")
    mine = [Chunk("Mine", "## Mine\nBody of my repo doc.", "my_repo/doc.md#mine")]
    stats = sync_chunks(session, FakeEmbedder(), mine, source="github_repo", verified=False, ref_prefix="my_repo/")
    assert stats.deleted == 0
    refs = {r.source_ref for r in session.execute(select(LibraryEntry)).scalars()}
    assert refs == {"myXrepo/doc.md#other", "my_repo/doc.md#mine"}


def test_removed_sections_are_deleted(session, tmp_path):
    import_master(session, FakeEmbedder(), FIXTURE)
    smaller = tmp_path / "master.md"
    smaller.write_text(FIXTURE.read_text().split("## SolPredict")[0])
    stats = import_master(session, FakeEmbedder(), smaller)
    rows = session.execute(select(LibraryEntry)).scalars().all()
    assert [r.title for r in rows] == ["Lattice"]
    assert stats.deleted == 1
