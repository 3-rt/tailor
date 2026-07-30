import re
from dataclasses import dataclass
from itertools import pairwise

MIN_CHUNK_CHARS = 40
# A section this long holds independent subjects rather than one. master.md's Backlog / Notes is 34k
# characters of separate stories, and a citation reading `master.md#backlog-notes` tells a reader
# nothing about which story a claim came from.
BULLET_SPLIT_MIN_CHARS = 3000
BULLET_SPLIT_MIN_ITEMS = 4
# Slugs are citation identifiers, so they stay readable rather than reproducing a whole heading
# including its tech-stack tail.
SLUG_MAX_WORDS = 8

_H2 = re.compile(r"^## +", re.MULTILINE)
_H3 = re.compile(r"^### +", re.MULTILINE)
# Column-anchored on purpose: a wrapped continuation line and a nested sub-bullet are both indented,
# and neither starts a new item.
_BULLET = re.compile(r"^- +", re.MULTILINE)
_BULLET_LEAD = re.compile(r"^- +")
_BOLD_LEAD = re.compile(r"^\*\*(.+?)\*\*", re.DOTALL)
# The detail tail of a heading or bullet lead: a dash-delimited clause or a parenthetical aside.
# The em and en dash characters appear here because master.md's own headings use them; this is input
# data the pattern has to match, not prose, so the no-em-dash house rule does not apply to it.
_DETAIL = re.compile(r"\s+[\u2014\u2013-]\s+|\s+\(")
_EMPHASIS = re.compile(r"[*`_]")


@dataclass(frozen=True)
class Chunk:
    title: str
    content: str
    source_ref: str


def _short_title(text: str) -> str:
    """The human name at the head of a heading or bullet, without its trailing detail.

    A bullet leads with bolded text and a heading leads with a plain name, so both reduce to the
    first line up to the first dash clause or parenthetical.
    """
    text = text.strip()
    bold = _BOLD_LEAD.match(text)
    candidate = bold.group(1) if bold else text.split("\n", 1)[0]
    head = _DETAIL.split(candidate, maxsplit=1)[0]
    head = _EMPHASIS.sub("", head).strip().rstrip(".,:;")
    return head or candidate.strip()


def _slug(text: str) -> str:
    words = [w for w in re.sub(r"[^a-z0-9]+", " ", text.lower()).split() if w]
    return "-".join(words[:SLUG_MAX_WORDS]) or "section"


def _sections(text: str) -> list[tuple[str, str]]:
    """(heading, body) per `##` section, with any preamble first under the name `intro`."""
    parts = _H2.split(text)
    out = [("intro", parts[0].strip())]
    for part in parts[1:]:
        heading, _, body = part.partition("\n")
        out.append((heading.strip(), body.strip()))
    return out


def _by_subheading(body: str) -> list[tuple[str, str]] | None:
    """(title source, body) per `###` subsection, or None when the section has none.

    A leading title source of "" marks the section's own preamble, which belongs to the parent.
    """
    if not _H3.search(body):
        return None
    parts = _H3.split(body)
    out: list[tuple[str, str]] = []
    if parts[0].strip():
        out.append(("", parts[0].strip()))
    for part in parts[1:]:
        heading, _, sub = part.partition("\n")
        out.append((heading.strip(), f"### {heading.strip()}\n{sub.strip()}"))
    return out


def _by_bullet(body: str) -> list[tuple[str, str]] | None:
    """(title source, body) per top-level bullet, or None when this is not a list of separate items."""
    if len(body) < BULLET_SPLIT_MIN_CHARS:
        return None
    starts = [m.start() for m in _BULLET.finditer(body)]
    if len(starts) < BULLET_SPLIT_MIN_ITEMS:
        return None
    out: list[tuple[str, str]] = []
    if body[: starts[0]].strip():
        out.append(("", body[: starts[0]].strip()))
    bounds = starts + [len(body)]
    for start, end in pairwise(bounds):
        item = body[start:end].strip()
        out.append((_BULLET_LEAD.sub("", item), item))
    return out


def chunk_markdown(text: str, source_prefix: str) -> list[Chunk]:
    """One chunk per retrievable subject.

    A `##` section carrying `###` subsections becomes one chunk per subsection, and a long section
    that is really a list of separate items becomes one chunk per top-level bullet. Anything else
    stays whole, so a short list like `## Skills` is not shredded into uncitable fragments. Sub-chunk
    refs are parent-prefixed so a citation names both the section and the subject.
    """
    chunks: list[Chunk] = []
    seen: dict[str, int] = {}

    def add(title: str, content: str, slug: str) -> None:
        if len(content) < MIN_CHUNK_CHARS:
            return
        seen[slug] = seen.get(slug, 0) + 1
        ref = f"{source_prefix}#{slug}" if seen[slug] == 1 else f"{source_prefix}#{slug}-{seen[slug]}"
        chunks.append(Chunk(title=title, content=content, source_ref=ref))

    for heading, body in _sections(text):
        if heading == "intro":
            add("intro", body, "intro")
            continue
        parent_title = _short_title(heading)
        parent_slug = _slug(parent_title)
        parts = _by_subheading(body) or _by_bullet(body)
        if parts is None:
            add(parent_title, f"## {heading}\n{body}", parent_slug)
            continue
        for title_source, sub_body in parts:
            if not title_source:
                add(parent_title, f"## {heading}\n{sub_body}", parent_slug)
                continue
            title = _short_title(title_source)
            add(title, f"## {heading}\n{sub_body}", f"{parent_slug}-{_slug(title)}")
    return chunks
