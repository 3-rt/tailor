import re
import uuid
from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.library.chunker import infer_category, infer_details
from app.library.embedder import Embedder
from app.library.search import (
    SearchResult,
    format_search_results,
    search_library,
)
from app.memory.retrieve import (
    TAILOR_K,
    RetrievedMemory,
    format_memories,
    retrieve_memories,
)
from app.models import ResumeVersion
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.llm import extract, usage_of
from app.pipeline.state import (
    BulletPlan,
    JobState,
    ParsedJD,
    PlannedBullet,
    PlannedProject,
    PlannedRole,
)
from app.tailor.compile import CompileError, compile_pdf
from app.tailor.render import render_resume
from app.versions import next_version

RETRIEVAL_K = 12
MAX_REQUIREMENTS_IN_QUERY = 12
CATEGORY_ADD_K = 3

# The template requires Experience, Projects and Skills content. Generic relevance retrieval can
# legitimately return only one category, so missing categories get a focused verified-only scan.
CATEGORY_QUERIES = (
    ("experience", "professional work experience employment"),
    ("projects", "software engineering projects"),
    ("skills", "technical skills tools languages frameworks"),
)

TAILOR_PROMPT = """Select and reword resume content for one specific job application.

Job:
- Company: {company}
- Role: {role}
- What the posting asks for:
{requirements}

Company research:
{brief}

Basil's verified experience library. Each entry starts with the id you must cite for it:
---
{entries}
---
{memories}

Produce:
- roles: the Experience entries worth including, most relevant first. Use the job titles, employers, locations and dates exactly as the library states them.
- projects: the Projects entries worth including, most relevant first, with the stack and dates the library states.
- skills: the skills lines to print, each formatted "Group: item, item, item", ordered so the groups this posting cares about come first.
- rationale: one sentence on why this selection fits this posting.

Rules:
- Every bullet must set entry_id to the id of the library entry it came from. A bullet drawn from anything not listed above is not allowed.
- You may reword a bullet to use the posting's language. You may not change what it claims.
- Every number, metric, count and date in a bullet must already appear in that bullet's source entry, written the same way. If a number is not in the entry, leave it out rather than estimating one.
- Do not write a bullet about work the library does not describe.
- Keep each bullet to one line of a resume, roughly 25 to 40 words.
- Aim for 2 roles and 3 projects, at most 4 bullets each. This is a one page resume."""

# Same boundary as the draft node. A memory may reorder or reword what the library already supports.
# It may not introduce a role, a project, or a number, which is what _validate goes on enforcing
# against the retrieved entries regardless of what any memory says.
MEMORY_BLOCK = """
What Basil has taught you by editing past answers. These are instructions about what to emphasise and how to word it, not evidence:
---
{memories}
---
Apply the ones that fit this posting. A memory is never a source: it can never be cited, and it can never justify a bullet, a number, or a date the library entries above do not already state.
"""

# Every number in a bullet has to survive from the entry it cites, and matching bare digits is not
# enough: an entry saying "500 requests" must not license a bullet saying "over 500 users". A claim is
# therefore the number plus the qualifier in front of it ("over", "roughly", a trailing "+"), the
# subject it counts, the words modifying that subject, and the local owner before its relation. A
# bullet may drop context its source carried but never add context of its own. Thousands separators
# are normalised away, so a bullet writing "1,128" still matches a source writing "1128".
_NUMBER = re.compile(
    r"(?:(?P<prefix>"
    r"at\s+least|at\s+most|more\s+than|greater\s+than|less\s+than|up\s+to|"
    r"roughly|approximately|approximate|approx\.?|about|around|nearly|almost|over|under|"
    r">=|<=|[~\u2248<>\u2264\u2265]"
    r")\s*)?"
    r"(?<![\w])(?P<number>\d[\d,]*(?:\.\d+)?)"
    r"(?P<suffix>[+%]|[kKmMbBxX])?(?![\w])",
    re.IGNORECASE,
)
_CONTEXT_TOKEN = re.compile(r"[A-Za-z][A-Za-z0-9+#]*")
_CONTEXT_STOPS = {
    "across",
    "after",
    "and",
    "an",
    "as",
    "at",
    "a",
    "before",
    "but",
    "by",
    "for",
    "from",
    "had",
    "has",
    "have",
    "in",
    "into",
    "of",
    "on",
    "or",
    "over",
    "per",
    "that",
    "the",
    "through",
    "to",
    "under",
    "using",
    "via",
    "which",
    "while",
    "who",
    "with",
    "was",
    "were",
}
_APPROXIMATE = {
    "about",
    "approx",
    "approximate",
    "approximately",
    "around",
    "roughly",
    "~",
    "\u2248",
}
_LOWER_INCLUSIVE = {"at least", ">=", "\u2265"}
_LOWER_EXCLUSIVE = {"greater than", "more than", "over", ">"}
_UPPER_INCLUSIVE = {"at most", "up to", "<=", "\u2264"}
_UPPER_EXCLUSIVE = {"less than", "under", "<"}
_BELOW_APPROXIMATE = {"almost", "nearly"}
_CLAIM_RELATIONS = {
    "achieved",
    "allowed",
    "analyzed",
    "built",
    "correlated",
    "covered",
    "created",
    "cut",
    "delivered",
    "deployed",
    "flagged",
    "generated",
    "handled",
    "maintained",
    "managed",
    "observed",
    "processed",
    "reached",
    "reduced",
    "served",
    "shipped",
    "supported",
    "tagged",
    "trained",
}


@dataclass(frozen=True)
class _NumericClaim:
    value: str
    qualifier: str
    subject: str | None
    modifiers: frozenset[str]
    relation: str | None
    owners: frozenset[str]
    context: tuple[str, ...]


def _query(parsed: ParsedJD) -> str:
    return " ".join([parsed.role, *parsed.requirements[:MAX_REQUIREMENTS_IN_QUERY]])


def _result_category(result: SearchResult) -> str | None:
    return result.category or infer_category(result.content)


def _result_details(result: SearchResult) -> dict[str, object]:
    return result.details or infer_details(
        result.content,
        _result_category(result),
    )


def _retrieve(
    session: Session,
    embedder: Embedder,
    parsed: ParsedJD,
) -> list[SearchResult]:
    results = search_library(
        session,
        embedder,
        _query(parsed),
        k=RETRIEVAL_K,
        verified_only=True,
    )
    seen = {result.entry_id for result in results}
    for category, query_suffix in CATEGORY_QUERIES:
        if any(_result_category(result) == category for result in results):
            continue
        candidates = search_library(
            session,
            embedder,
            f"{parsed.role} {query_suffix}",
            k=CATEGORY_ADD_K,
            verified_only=True,
            category=category,
        )
        for candidate in candidates:
            if (
                candidate.entry_id not in seen
                and _result_category(candidate) == category
            ):
                results.append(candidate)
                seen.add(candidate.entry_id)
    missing = [
        category
        for category, _ in CATEGORY_QUERIES
        if not any(
            _result_category(result) == category
            for result in results
        )
    ]
    if missing:
        raise ValueError(
            "no verified library entries matched required categories: "
            + ", ".join(missing)
        )
    return results


def _normalize_context_token(token: str) -> str:
    token = token.casefold()
    if token.endswith("ies") and len(token) > 4:
        return token[:-3] + "y"
    if (
        token.endswith("s")
        and len(token) > 3
        and not token.endswith(("is", "ss", "us"))
    ):
        return token[:-1]
    return token


def _context_after(
    text: str,
    end: int,
) -> tuple[str | None, frozenset[str]]:
    tail = text[end:]
    tokens: list[str] = []
    cursor = 0
    for token_match in _CONTEXT_TOKEN.finditer(tail):
        separator = tail[cursor : token_match.start()]
        if "\n" in separator or re.search(r"[.!?;:,]", separator):
            break
        token = _normalize_context_token(token_match.group(0))
        if token in _CONTEXT_STOPS:
            break
        tokens.append(token)
        cursor = token_match.end()
        if len(tokens) == 4:
            break
    if not tokens:
        return None, frozenset()
    return tokens[-1], frozenset(tokens[:-1])


def _subject_before(text: str, start: int) -> str | None:
    head = text[:start]
    boundary = max(
        (head.rfind(character) for character in "\n.!?;:"),
        default=-1,
    )
    tokens = [
        _normalize_context_token(match.group(0))
        for match in _CONTEXT_TOKEN.finditer(head[boundary + 1 :])
    ]
    meaningful = [
        token for token in tokens if token not in _CONTEXT_STOPS
    ]
    return meaningful[-1] if meaningful else None


def _claim_before(
    text: str,
    start: int,
) -> tuple[str | None, frozenset[str], tuple[str, ...]]:
    head = text[:start]
    boundary = max(
        (head.rfind(character) for character in "\n.!?;:,"),
        default=-1,
    )
    tokens = [
        _normalize_context_token(match.group(0))
        for match in _CONTEXT_TOKEN.finditer(head[boundary + 1 :])
    ]
    meaningful = [
        token for token in tokens if token not in _CONTEXT_STOPS
    ]
    if not meaningful:
        return None, frozenset(), ()

    relation = (
        meaningful[-1]
        if meaningful[-1] in _CLAIM_RELATIONS
        else None
    )
    owner_tokens = meaningful[:-1] if relation else meaningful
    previous_relation = max(
        (
            index
            for index, token in enumerate(owner_tokens)
            if token in _CLAIM_RELATIONS
        ),
        default=-1,
    )
    owners = owner_tokens[previous_relation + 1 :][-3:]
    return relation, frozenset(owners), tuple(meaningful)


def _qualifier(match: re.Match[str]) -> str:
    prefix = (match.group("prefix") or "").casefold().rstrip(".")
    prefix = re.sub(r"\s+", " ", prefix)
    if prefix in _APPROXIMATE:
        qualifier = "approximate"
    elif prefix in _LOWER_INCLUSIVE:
        qualifier = "lower-inclusive"
    elif prefix in _LOWER_EXCLUSIVE:
        qualifier = "lower-exclusive"
    elif prefix in _UPPER_INCLUSIVE:
        qualifier = "upper-inclusive"
    elif prefix in _UPPER_EXCLUSIVE:
        qualifier = "upper-exclusive"
    elif prefix in _BELOW_APPROXIMATE:
        qualifier = "below-approximate"
    else:
        qualifier = "exact"
    if match.group("suffix") == "+":
        if qualifier == "exact":
            return "lower-inclusive"
        if qualifier != "lower-inclusive":
            return f"{qualifier}+lower-inclusive"
    return qualifier


def _numeric_claims(text: str) -> list[_NumericClaim]:
    claims: list[_NumericClaim] = []
    for match in _NUMBER.finditer(text):
        suffix = match.group("suffix") or ""
        value = match.group("number").replace(",", "")
        if suffix != "+":
            value += suffix.casefold()
        subject, modifiers = _context_after(text, match.end())
        if subject is None:
            subject = _subject_before(text, match.start())
        relation, owners, context = _claim_before(text, match.start())
        claims.append(
            _NumericClaim(
                value=value,
                qualifier=_qualifier(match),
                subject=subject,
                modifiers=modifiers,
                relation=relation,
                owners=owners,
                context=context,
            )
        )
    return claims


def _supports_claim_context(
    source: _NumericClaim,
    candidate: _NumericClaim,
) -> bool:
    if source.relation is None or candidate.relation is None:
        return source.context == candidate.context
    return (
        source.relation == candidate.relation
        and candidate.owners <= source.owners
        and (not source.owners or bool(candidate.owners))
    )


def _supports_numeric_claim(
    source: _NumericClaim,
    candidate: _NumericClaim,
) -> bool:
    return (
        source.value == candidate.value
        and source.qualifier == candidate.qualifier
        and source.subject == candidate.subject
        and candidate.modifiers <= source.modifiers
        and _supports_claim_context(source, candidate)
    )


def _claim_label(claim: _NumericClaim) -> str:
    return " ".join(
        part
        for part in (claim.qualifier, claim.value, claim.subject)
        if part
    )


def _validate(plan: BulletPlan, results: list[SearchResult]) -> BulletPlan:
    """Drop every bullet that cannot be traced back to the entry it names.

    Both rules are enforced here rather than trusted to the prompt. A bullet citing an entry that was
    never retrieved has a hallucinated source. A bullet carrying a number its source entry does not
    contain has a fabricated metric, which is the single worst thing this product could ship. An
    entry left with no bullets is dropped whole, because a heading with nothing under it reads as an
    omission rather than as a filtered claim.
    """
    by_id = {r.entry_id: r for r in results}
    dropped: list[str] = []

    def source_for(
        bullet: PlannedBullet,
        category: str,
        required_details: set[str],
    ) -> SearchResult | None:
        entry = by_id.get(bullet.entry_id)
        if entry is None:
            dropped.append(f"unknown entry {bullet.entry_id}: {bullet.text}")
            return None
        if _result_category(entry) != category:
            dropped.append(
                f"{entry.source_ref} is not {category}: {bullet.text}"
            )
            return None
        details = _result_details(entry)
        missing = required_details - details.keys()
        if missing:
            dropped.append(
                f"missing {', '.join(sorted(missing))} in "
                f"{entry.source_ref}: {bullet.text}"
            )
            return None
        source_claims = _numeric_claims(entry.content)
        unsupported = [
            claim
            for claim in _numeric_claims(bullet.text)
            if not any(
                _supports_numeric_claim(source, claim)
                for source in source_claims
            )
        ]
        if unsupported:
            dropped.append(
                f"numeric claims not in {entry.source_ref} "
                f"({', '.join(_claim_label(claim) for claim in unsupported)}): "
                f"{bullet.text}"
            )
            return None
        return entry

    role_bullets: dict[str, list[PlannedBullet]] = {}
    for role in plan.roles:
        for bullet in role.bullets:
            entry = source_for(
                bullet,
                "experience",
                {"title", "org", "location", "dates"},
            )
            if entry is None:
                continue
            role_bullets.setdefault(entry.entry_id, []).append(bullet)

    roles: list[PlannedRole] = []
    for entry_id, bullets in role_bullets.items():
        entry = by_id[entry_id]
        details = _result_details(entry)
        roles.append(
            PlannedRole(
                title=str(details["title"]),
                org=str(details["org"]),
                location=str(details["location"]),
                dates=str(details["dates"]),
                bullets=bullets,
            )
        )

    project_bullets: dict[str, list[PlannedBullet]] = {}
    for project in plan.projects:
        for bullet in project.bullets:
            entry = source_for(
                bullet,
                "projects",
                {"name", "stack", "dates"},
            )
            if entry is None:
                continue
            project_bullets.setdefault(entry.entry_id, []).append(bullet)

    projects: list[PlannedProject] = []
    for entry_id, bullets in project_bullets.items():
        details = _result_details(by_id[entry_id])
        link = details.get("link")
        projects.append(
            PlannedProject(
                name=str(details["name"]),
                stack=str(details["stack"]),
                dates=str(details["dates"]),
                link=link if isinstance(link, str) else None,
                bullets=bullets,
            )
        )

    grounded_skills: dict[str, str] = {}
    for result in results:
        if _result_category(result) != "skills":
            continue
        details = _result_details(result)
        for skill in details.get("skills", []):
            if not isinstance(skill, str):
                continue
            label, separator, _ = skill.partition(":")
            if separator:
                grounded_skills.setdefault(label.strip().casefold(), skill)

    skills: list[str] = []
    seen_skills: set[str] = set()
    for skill in plan.skills:
        label, separator, _ = skill.partition(":")
        key = label.strip().casefold()
        grounded = grounded_skills.get(key) if separator else None
        if grounded is None:
            dropped.append(f"skill not in a retrieved entry: {skill}")
            continue
        if key not in seen_skills:
            skills.append(grounded)
            seen_skills.add(key)

    return plan.model_copy(
        update={
            "roles": roles,
            "projects": projects,
            "skills": skills,
            "dropped": dropped,
        }
    )


def tailor_node(state: JobState, deps: NodeDeps) -> tuple[JobState, Usage]:
    """Select verified entries, plan the bullets, render the resume, compile it. Never raises.

    A LaTeX failure is not a run failure: the .tex and the plan are stored with the error and the run
    goes on to drafting, which is the fallback spec section 5 asks for.
    """
    if state.parsed is None:
        raise ValueError("tailor_node requires a parsed JD; run ingest first")
    session, embedder, artifacts_dir = deps.require_retrieval()

    # Bound before the try so the failure path can report what the validator threw away. A plan whose
    # every bullet was dropped fails inside render_resume, and "no usable entries" on its own does not
    # tell anyone why.
    plan: BulletPlan | None = None
    memories: list[RetrievedMemory] = []
    usage = Usage.zero()
    try:
        results = _retrieve(session, embedder, state.parsed)
        if not results:
            raise ValueError("no verified library entries matched this posting")
        memories = retrieve_memories(
            session,
            embedder,
            _query(state.parsed),
            company=state.parsed.company,
            role=state.parsed.role,
            k=TAILOR_K,
        )
        drafted, usage = extract(
            deps.llm,
            TAILOR_PROMPT.format(
                company=state.parsed.company,
                role=state.parsed.role,
                requirements="\n".join(
                    f"- {r}" for r in state.parsed.requirements
                )
                or "- not stated",
                brief=state.brief.summary
                if state.brief
                else "no research available",
                entries=format_search_results(results),
                memories=MEMORY_BLOCK.format(
                    memories=format_memories(memories)
                )
                if memories
                else "",
            ),
            BulletPlan,
            max_tokens=8192,
            effort="high",
        )
        plan = _validate(drafted, results)
        tex = render_resume(plan)
    except Exception as exc:  # noqa: BLE001
        # Deliberately blind, matching ingest and research: a rate limit or a transport error from the
        # SDK is not an LLMError, and letting one escape would break this node's contract.
        reason = str(exc)
        if plan is not None and plan.dropped:
            reason = f"{reason}. dropped: {'; '.join(plan.dropped)}"
        return state.model_copy(
            update={
                "plan": plan,
                "failed_node": "tailor",
                "error": reason,
            }
        ), usage + usage_of(exc)

    # Numbered before compiling so the PDF filename is unique per version and a re-run can never
    # overwrite the resume a reviewer is looking at.
    version = next_version(
        session,
        ResumeVersion,
        ResumeVersion.job_id == uuid.UUID(state.job_id),
    )

    pdf_path: str | None = None
    compile_error: str | None = None
    try:
        pdf = compile_pdf(
            tex,
            artifacts_dir / str(state.job_id),
            name=f"resume-v{version}",
        )
        pdf_path = str(pdf.relative_to(artifacts_dir))
    except CompileError as exc:
        compile_error = str(exc)

    session.add(
        ResumeVersion(
            job_id=uuid.UUID(state.job_id),
            version=version,
            plan=plan.model_dump(mode="json"),
            tex=tex,
            pdf_path=pdf_path,
            compile_error=compile_error,
            applied_memory_ids=[m.memory_id for m in memories],
        )
    )
    session.flush()

    return state.model_copy(
        update={
            "plan": plan,
            "resume_pdf_path": pdf_path,
            "resume_compile_error": compile_error,
            "failed_node": None,
            "error": None,
        }
    ), usage
