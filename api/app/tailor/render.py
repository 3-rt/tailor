import re
import unicodedata
from pathlib import Path

from app.config import settings
from app.pipeline.state import BulletPlan, PlannedBullet, PlannedProject, PlannedRole

TEMPLATE = Path(__file__).with_name("template.tex")

NAME_MARKER = "%%NAME%%"
CONTACT_MARKER = "%%CONTACT%%"
EXPERIENCE_MARKER = "%%EXPERIENCE%%"
PROJECTS_MARKER = "%%PROJECTS%%"
SKILLS_MARKER = "%%SKILLS%%"

# Backslash is listed first and its replacement contains none of the other specials, so a single pass
# over the characters cannot double-escape.
_ESCAPES = {
    "\\": r"\textbackslash{}",
    "&": r"\&",
    "%": r"\%",
    "$": r"\$",
    "#": r"\#",
    "_": r"\_",
    "{": r"\{",
    "}": r"\}",
    "~": r"\textasciitilde{}",
    "^": r"\textasciicircum{}",
    "<": r"\textless{}",
    ">": r"\textgreater{}",
}
# A url is handed to \href unescaped, so only a conservative shape gets through. Anything else loses
# its link rather than breaking the compile or smuggling markup into the document.
_SAFE_URL = re.compile(r"^https://[A-Za-z0-9._/-]+$")
_UNICODE_TEXT = {
    ord("\u00a0"): " ",
    ord("\u00b1"): "+/-",
    ord("\u00b7"): " - ",
    ord("\u2010"): "-",
    ord("\u2011"): "-",
    ord("\u2012"): "-",
    ord("\u2013"): "--",
    ord("\u2014"): "-",
    ord("\u2018"): "'",
    ord("\u2019"): "'",
    ord("\u201c"): '"',
    ord("\u201d"): '"',
    ord("\u2022"): "*",
    ord("\u2026"): "...",
    ord("\u2192"): "->",
    ord("\u2248"): "~",
    ord("\u2264"): "<=",
    ord("\u2265"): ">=",
    ord("\u00d7"): "x",
    ord("\u00f7"): "/",
}


def _ascii_text(text: str) -> str:
    normalized = unicodedata.normalize(
        "NFKD",
        text.translate(_UNICODE_TEXT),
    )
    out: list[str] = []
    for character in normalized:
        if unicodedata.combining(character):
            continue
        if character in "\n\t" or 32 <= ord(character) <= 126:
            out.append(character)
        else:
            out.append("?")
    # Whitespace collapses last, after the newlines above have served as ordinary separators. A blank
    # line inside a `\resumeItem{...}` argument is a `\par`, which TeX refuses in a short argument, so
    # model prose that arrives with a paragraph break would fail the compile rather than render.
    return re.sub(r"\s+", " ", "".join(out)).strip()


def latex_escape(text: str) -> str:
    """Make model-written prose safe to drop into the template.

    A stray `%` would comment out the rest of its line and silently truncate a bullet in a PDF a
    human then sends to an employer, so this is correctness rather than tidiness.
    """
    return "".join(
        _ESCAPES.get(character, character)
        for character in _ascii_text(text)
    )


def _items(bullets: list[PlannedBullet]) -> str:
    lines = ["        \\resumeItemListStart"]
    lines += [f"            \\resumeItem{{{latex_escape(b.text)}}}" for b in bullets]
    lines.append("        \\resumeItemListEnd")
    return "\n".join(lines)


def _role(role: PlannedRole) -> str:
    return "\n".join(
        [
            "    \\resumeSubheading",
            f"        {{{latex_escape(role.title)}}}{{{latex_escape(role.dates)}}}",
            f"        {{{latex_escape(role.org)}}}{{{latex_escape(role.location)}}}",
            _items(role.bullets),
        ]
    )


def _project(project: PlannedProject) -> str:
    head = f"\\textbf{{{latex_escape(project.name)}}} $|$ \\emph{{{latex_escape(project.stack)}}}"
    if project.link and _SAFE_URL.match(project.link):
        head += f" $|$ \\href{{{project.link}}}{{GitHub}}"
    return "\n".join(
        [
            "    \\resumeProjectHeading",
            f"        {{{head}}}{{{latex_escape(project.dates)}}}",
            _items(project.bullets),
        ]
    )


def _skills(lines: list[str]) -> str:
    out = []
    for line in lines:
        label, _, value = line.partition(":")
        out.append(
            f"        \\textbf{{{latex_escape(label.strip())}}}"
            f"{{: {latex_escape(value.strip())}}} \\\\"
        )
    return "\n".join(out)


def _contact() -> str:
    """Build the header contact line from configuration.

    The template is vendored and public, so it holds placeholders rather than anybody's real details.
    Each field is omitted when empty, because a header printing an empty phone slot or a bare `$|$`
    separator looks like a rendering bug on a document a human is about to send to an employer.
    """
    parts: list[str] = []
    if settings.resume_email:
        parts.append(
            f"\\href{{mailto:{settings.resume_email}}}{{{latex_escape(settings.resume_email)}}}"
        )
    if settings.resume_phone:
        parts.append(f"\\small {latex_escape(settings.resume_phone)}")
    for url in (settings.resume_linkedin, settings.resume_github, settings.resume_website):
        if url:
            shown = url.removeprefix("https://").removeprefix("http://").removesuffix("/")
            target = url if url.startswith(("https://", "http://")) else f"https://{url}"
            parts.append(f"\\href{{{target}}}{{{latex_escape(shown)}}}")
    return " $|$\n    ".join(parts)


def render_resume(plan: BulletPlan, template: Path = TEMPLATE) -> str:
    """Fill the vendored template from a validated bullet plan.

    Entries whose bullets were all dropped by the validator are skipped, because an entry heading
    with no bullets under it reads as an omission. If that leaves a section empty the whole render
    fails: `\\begin{itemize}` with no `\\item` is a LaTeX error, and failing here with a readable
    message beats failing inside pdflatex with a stack of TeX diagnostics.
    """
    roles = [r for r in plan.roles if r.bullets]
    projects = [p for p in plan.projects if p.bullets]
    if not roles or not projects or not plan.skills:
        raise ValueError(
            "plan has no usable experience, project or skills entries after validation"
        )

    return (
        template.read_text()
        .replace(NAME_MARKER, latex_escape(settings.resume_name))
        .replace(CONTACT_MARKER, _contact())
        .replace(EXPERIENCE_MARKER, "\n".join(_role(r) for r in roles))
        .replace(PROJECTS_MARKER, "\n".join(_project(p) for p in projects))
        .replace(SKILLS_MARKER, _skills(plan.skills))
    )
