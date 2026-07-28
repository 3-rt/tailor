import re
from dataclasses import dataclass

MIN_CHUNK_CHARS = 40


@dataclass(frozen=True)
class Chunk:
    title: str
    content: str
    source_ref: str


def _slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-") or "section"


def chunk_markdown(text: str, source_prefix: str) -> list[Chunk]:
    """One chunk per ## section; preamble becomes an intro chunk; short sections are dropped."""
    chunks: list[Chunk] = []
    seen: dict[str, int] = {}

    def add(title: str, content: str) -> None:
        slug = _slug(title)
        seen[slug] = seen.get(slug, 0) + 1
        ref = f"{source_prefix}#{slug}" if seen[slug] == 1 else f"{source_prefix}#{slug}-{seen[slug]}"
        chunks.append(Chunk(title=title, content=content, source_ref=ref))

    parts = re.split(r"^## +", text, flags=re.MULTILINE)
    intro = parts[0].strip()
    if len(intro) >= MIN_CHUNK_CHARS:
        add("intro", intro)
    for part in parts[1:]:
        title, _, body = part.partition("\n")
        title, body = title.strip(), body.strip()
        if len(body) >= MIN_CHUNK_CHARS:
            add(title, f"## {title}\n{body}")
    return chunks
