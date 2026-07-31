import re
from dataclasses import dataclass, field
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
_H2_LINE = re.compile(r"^## +(.+?)\s*$", re.MULTILINE)
_H3_LINE = re.compile(r"^### +(.+?)\s*$", re.MULTILINE)
_DATE_LINE = re.compile(r"^\*([^*\n]+)\*\s*$", re.MULTILINE)
_ROLE_HEADING = re.compile(
    r"^(?P<title>.+?)\s+[\u2014\u2013-]\s+"
    r"(?P<org>.+?)\s+\((?P<location>[^()]*)\)\s*$"
)
_PROJECT_HEADING = re.compile(
    r"^(?P<name>.+?)\s+[\u2014\u2013-]\s+\*(?P<stack>.+?)\*\s*$"
)
_GITHUB_LINK = re.compile(
    r"^links:\s*.*?\bGitHub\s+(https://[^\s\u00b7]+)",
    re.IGNORECASE | re.MULTILINE,
)
_SKILL_LINE = re.compile(
    r"^- +\*\*(?P<label>[^*]+?):\*\*\s*(?P<value>.+?)\s*$",
    re.MULTILINE,
)
_MARKDOWN_ESCAPE = re.compile(r"\\([#&_%$])")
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

_EXPERIENCE_HEADINGS = {
    "experience",
    "professional-experience",
    "work-experience",
    "employment",
    "employment-history",
    "work-history",
}
_PROJECT_HEADINGS = {
    "project",
    "projects",
    "personal-projects",
    "selected-projects",
    "portfolio",
}
_SKILL_HEADINGS = {
    "skills",
    "technical-skills",
    "technologies",
}


@dataclass(frozen=True)
class Chunk:
    title: str
    content: str
    source_ref: str
    category: str | None = None
    details: dict[str, object] = field(default_factory=dict)

    def __post_init__(self) -> None:
        category = self.category or infer_category(self.content)
        details = self.details or infer_details(self.content, category)
        object.__setattr__(self, "category", category)
        object.__setattr__(self, "details", dict(details))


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


def _category(heading: str) -> str:
    slug = _slug(heading)
    if slug in _EXPERIENCE_HEADINGS:
        return "experience"
    if slug in _PROJECT_HEADINGS:
        return "projects"
    if slug in _SKILL_HEADINGS:
        return "skills"
    return slug


def infer_category(content: str) -> str | None:
    subheading = _H3_LINE.search(content)
    if subheading:
        heading = subheading.group(1).strip()
        if _ROLE_HEADING.fullmatch(heading):
            return "experience"
        if _PROJECT_HEADING.fullmatch(heading):
            return "projects"
    if _SKILL_LINE.search(content):
        return "skills"
    heading = _H2_LINE.search(content)
    return _category(heading.group(1)) if heading else None


def _skill_text(match: re.Match[str]) -> str:
    value = _MARKDOWN_ESCAPE.sub(r"\1", match.group("value").strip())
    return f"{match.group('label').strip()}: {value}"


def infer_details(
    content: str,
    category: str | None = None,
) -> dict[str, object]:
    category = category or infer_category(content)
    heading_match = _H3_LINE.search(content)
    heading = heading_match.group(1).strip() if heading_match else ""
    date_match = _DATE_LINE.search(content)
    dates = date_match.group(1).strip() if date_match else None

    if category == "experience":
        role = _ROLE_HEADING.fullmatch(heading)
        if role is None:
            return {}
        title = role.group("title").strip()
        aliases = [title]
        functional = re.search(
            r"resume uses[^\n]*?title\s+\*{0,2}[\"\u201c](.+?)[\"\u201d]\*{0,2}",
            content,
            re.IGNORECASE,
        )
        if functional and functional.group(1).strip() not in aliases:
            aliases.append(functional.group(1).strip())
        for changed in re.finditer(
            r"[\"\u201c](?P<old>.+?)[\"\u201d]\s*(?:->|\u2192)\s*"
            r"[\"\u201c](?P<new>.+?)[\"\u201d]",
            content,
        ):
            if changed.group("old").strip().casefold() == title.casefold():
                replacement = changed.group("new").strip()
                if replacement not in aliases:
                    aliases.append(replacement)
        details: dict[str, object] = {
            "title": title,
            "org": role.group("org").strip(),
            "location": role.group("location").strip(),
            "title_aliases": aliases,
        }
        if dates:
            details["dates"] = dates
        return details

    if category == "projects":
        project = _PROJECT_HEADING.fullmatch(heading)
        if project is None:
            return {}
        details = {
            "name": project.group("name").strip(),
            "stack": project.group("stack").strip(),
        }
        if dates:
            details["dates"] = dates
        link = _GITHUB_LINK.search(content)
        if link:
            details["link"] = link.group(1).rstrip(".,)")
        return details

    if category == "skills":
        skills = [_skill_text(match) for match in _SKILL_LINE.finditer(content)]
        return {"skills": skills} if skills else {}

    return {}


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

    def add(
        title: str,
        content: str,
        slug: str,
    ) -> None:
        if len(content) < MIN_CHUNK_CHARS:
            return
        seen[slug] = seen.get(slug, 0) + 1
        ref = f"{source_prefix}#{slug}" if seen[slug] == 1 else f"{source_prefix}#{slug}-{seen[slug]}"
        chunks.append(
            Chunk(
                title=title,
                content=content,
                source_ref=ref,
            )
        )

    for heading, body in _sections(text):
        if heading == "intro":
            add("intro", body, "intro")
            continue
        parent_title = _short_title(heading)
        parent_slug = _slug(parent_title)
        parts = _by_subheading(body) or _by_bullet(body)
        if parts is None:
            add(
                parent_title,
                f"## {heading}\n{body}",
                parent_slug,
            )
            continue
        for title_source, sub_body in parts:
            if not title_source:
                add(
                    parent_title,
                    f"## {heading}\n{sub_body}",
                    parent_slug,
                )
                continue
            title = _short_title(title_source)
            add(
                title,
                f"## {heading}\n{sub_body}",
                f"{parent_slug}-{_slug(title)}",
            )
    return chunks
