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

NESTED = """## Projects

### Lattice - *TypeScript, Node.js, Express*
*Mar 2026 - Present*

- Built a relay server routing tasks across agents with a Thompson Sampling router
- Shipped a dashboard streaming live agent activity over SSE with full event replay

### SolPredict - *Python, PyTorch, scikit-learn*
*Mar 2026*

- Trained models reaching 0.75 test R2 on the 1,128 molecule ESOL benchmark dataset
"""

LISTY = "## Backlog / Notes\n\nDrop anything worth remembering here and we polish it later on.\n\n" + "".join(
    f"- **Item number {i} (confirmed 2026-07-26).** {'filler prose ' * 60}\n"
    "  - a nested sub-bullet that must not become its own chunk\n"
    for i in range(5)
)


def test_chunks_by_heading():
    titles = [c.title for c in chunk_markdown(DOC, source_prefix="master.md")]
    assert titles == ["intro", "Lattice", "SolPredict"]


def test_drops_tiny_sections():
    assert all(c.title != "Tiny" for c in chunk_markdown(DOC, source_prefix="master.md"))


def test_source_refs_stable_and_unique():
    refs = [c.source_ref for c in chunk_markdown(DOC, source_prefix="master.md")]
    assert refs == ["master.md#intro", "master.md#lattice", "master.md#solpredict"]
    assert len(set(refs)) == len(refs)


def test_duplicate_titles_get_suffixes():
    doc = "## Role\n" + ("a" * 50) + "\n## Role\n" + ("b" * 50)
    refs = [c.source_ref for c in chunk_markdown(doc, source_prefix="x.md")]
    assert refs == ["x.md#role", "x.md#role-2"]


def test_content_keeps_heading_and_bullets():
    lattice = next(c for c in chunk_markdown(DOC, source_prefix="master.md") if c.title == "Lattice")
    assert lattice.content.startswith("## Lattice")
    assert "Thompson Sampling" in lattice.content


def test_subheadings_become_separate_chunks():
    chunks = chunk_markdown(NESTED, source_prefix="master.md")
    assert [c.title for c in chunks] == ["Lattice", "SolPredict"]
    assert [c.source_ref for c in chunks] == ["master.md#projects-lattice", "master.md#projects-solpredict"]


def test_subheading_chunk_carries_parent_and_own_body():
    lattice = next(c for c in chunk_markdown(NESTED, source_prefix="master.md") if c.title == "Lattice")
    assert lattice.content.startswith("## Projects\n### Lattice")
    assert "Thompson Sampling" in lattice.content
    assert "ESOL" not in lattice.content, "a project chunk must not carry a sibling project's claims"


def test_long_bullet_list_splits_per_item():
    chunks = chunk_markdown(LISTY, source_prefix="master.md")
    items = [c for c in chunks if c.title.startswith("Item number")]
    assert len(items) == 5
    assert items[0].source_ref == "master.md#backlog-notes-item-number-0"
    assert "filler prose" in items[0].content
    assert "Item number 1" not in items[0].content


def test_bullet_split_keeps_nested_bullets_with_their_item():
    items = [c for c in chunk_markdown(LISTY, source_prefix="master.md") if c.title.startswith("Item")]
    assert len(items) == 5
    assert all("nested sub-bullet" in c.content for c in items)


def test_short_bullet_section_stays_whole():
    doc = "## Skills\n" + "".join(f"- **Group {i}:** one, two, three, four, five\n" for i in range(5))
    chunks = chunk_markdown(doc, source_prefix="master.md")
    assert [c.title for c in chunks] == ["Skills"]
    assert "Group 4" in chunks[0].content


def test_slug_drops_heading_detail_tail():
    doc = "## Projects\n\n### Hermes - *React, Electron, Stagehand, Gemini, Groq, BrowserBase*\n" + (
        "body text " * 20
    )
    chunk = chunk_markdown(doc, source_prefix="master.md")[0]
    assert chunk.title == "Hermes"
    assert chunk.source_ref == "master.md#projects-hermes"
