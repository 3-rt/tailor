from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import delete, true
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.library.chunker import Chunk, chunk_markdown
from app.library.embedder import Embedder
from app.models import LibraryEntry


@dataclass(frozen=True)
class ImportStats:
    imported: int
    deleted: int


def sync_chunks(
    session: Session,
    embedder: Embedder,
    chunks: list[Chunk],
    source: str,
    verified: bool,
    ref_prefix: str,
) -> ImportStats:
    """Upsert by source_ref (existing verified flags survive re-import) and delete stale refs under ref_prefix."""
    if chunks:
        embeddings = embedder.embed([c.content for c in chunks])
        for chunk, emb in zip(chunks, embeddings):
            stmt = (
                insert(LibraryEntry)
                .values(
                    source=source,
                    source_ref=chunk.source_ref,
                    title=chunk.title,
                    content=chunk.content,
                    category=chunk.category,
                    details=chunk.details,
                    verified=verified,
                    embedding=emb,
                )
                .on_conflict_do_update(
                    index_elements=["source_ref"],
                    set_={
                        "title": chunk.title,
                        "content": chunk.content,
                        "category": chunk.category,
                        "details": chunk.details,
                        "embedding": emb,
                    },
                )
            )
            session.execute(stmt)
    refs = [c.source_ref for c in chunks]
    result = session.execute(
        delete(LibraryEntry).where(
            LibraryEntry.source_ref.startswith(ref_prefix, autoescape=True),
            LibraryEntry.source_ref.notin_(refs) if refs else true(),
        )
    )
    session.commit()
    return ImportStats(imported=len(chunks), deleted=result.rowcount)


def import_master_text(session: Session, embedder: Embedder, text: str) -> ImportStats:
    """The single verified import boundary, shared by the local path and the S3 object.

    `source_prefix` is the literal "master.md" regardless of where the text came from, so every
    `source_ref` stays stable across a local import and a deployed one. Changing it would rewrite
    every reference, orphan existing draft citations, and break the labelled retrieval cases.
    """
    chunks = chunk_markdown(text, source_prefix="master.md")
    return sync_chunks(
        session,
        embedder,
        chunks,
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )


def import_master(session: Session, embedder: Embedder, path: Path) -> ImportStats:
    return import_master_text(session, embedder, path.read_text())
