from app.library.chunker import chunk_markdown

DOC = """Some intro text that is long enough to keep as its own chunk here.

## Lattice
- Built multi-agent orchestration with Thompson Sampling router
- Shipped DAG workflows

## SolPredict
Solubility prediction for chemistry with classical ML models trained on lab data.

## Tiny
x
"""


def test_chunks_by_heading():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    titles = [c.title for c in chunks]
    assert titles == ["intro", "Lattice", "SolPredict"]


def test_drops_tiny_sections():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    assert all(c.title != "Tiny" for c in chunks)


def test_source_refs_stable_and_unique():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    refs = [c.source_ref for c in chunks]
    assert refs == ["master.md#intro", "master.md#lattice", "master.md#solpredict"]
    assert len(set(refs)) == len(refs)


def test_duplicate_titles_get_suffixes():
    doc = "## Role\n" + ("a" * 50) + "\n## Role\n" + ("b" * 50)
    refs = [c.source_ref for c in chunk_markdown(doc, source_prefix="x.md")]
    assert refs == ["x.md#role", "x.md#role-2"]


def test_content_keeps_heading_and_bullets():
    chunks = chunk_markdown(DOC, source_prefix="master.md")
    lattice = next(c for c in chunks if c.title == "Lattice")
    assert lattice.content.startswith("## Lattice")
    assert "Thompson Sampling" in lattice.content
