import re
import uuid

from sqlalchemy.orm import Session

from app.library.chunker import infer_category, infer_details
from app.library.embedder import Embedder
from app.library.search import (
    SearchResult,
    format_search_results,
    search_library,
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

RETRIEVAL_K = 12
MAX_REQUIREMENTS_IN_QUERY = 12
CATEGORY_ADD_K = 3

# The template requires at least one Experience and one Projects entry. Generic relevance retrieval
# can legitimately return only one category, so missing categories get a focused verified-only scan.
CATEGORY_QUERIES = (
    ("experience", "professional work experience employment"),
    ("projects", "software engineering projects"),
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

# Every digit run in a bullet has to appear in the entry it claims to come from. Thousands separators
# are normalised away so "800" still matches a source that writes "800" and a bullet that writes
# "1,128" still matches a source that writes "1128".
_NUMBER = re.compile(r"\d[\d,]*(?:\.\d+)?")


def _query(parsed: ParsedJD) -> str:
    return " ".join([parsed.role, *parsed.requirements[:MAX_REQUIREMENTS_IN_QUERY]])


def _result_category(result: SearchResult) -> str | None:
    return result.category or infer_category(result.content)


def _result_details(result: SearchResult) -> dict[str, object]:
    inferred = infer_details(result.content, _result_category(result))
    return result.details if result.details == inferred else inferred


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
            if candidate.entry_id not in seen:
                results.append(candidate)
                seen.add(candidate.entry_id)
    return results


def _digits(text: str) -> set[str]:
    return {m.group(0).replace(",", "") for m in _NUMBER.finditer(text)}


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
        invented = _digits(bullet.text) - _digits(entry.content)
        if invented:
            dropped.append(
                f"numbers not in {entry.source_ref} "
                f"({', '.join(sorted(invented))}): {bullet.text}"
            )
            return None
        return entry

    role_bullets: dict[str, list[PlannedBullet]] = {}
    role_titles: dict[str, str] = {}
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
            role_titles.setdefault(entry.entry_id, role.title)

    roles: list[PlannedRole] = []
    for entry_id, bullets in role_bullets.items():
        entry = by_id[entry_id]
        details = _result_details(entry)
        canonical_title = str(details["title"])
        aliases = {
            str(alias).casefold(): str(alias)
            for alias in details.get("title_aliases", [canonical_title])
        }
        title = aliases.get(
            role_titles[entry_id].strip().casefold(),
            canonical_title,
        )
        roles.append(
            PlannedRole(
                title=title,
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
    usage = Usage.zero()
    try:
        results = _retrieve(session, embedder, state.parsed)
        if not results:
            raise ValueError("no verified library entries matched this posting")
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
            update={"failed_node": "tailor", "error": reason}
        ), usage + usage_of(exc)

    pdf_path: str | None = None
    compile_error: str | None = None
    try:
        pdf = compile_pdf(tex, artifacts_dir / str(state.job_id))
        pdf_path = str(pdf.relative_to(artifacts_dir))
    except CompileError as exc:
        compile_error = str(exc)

    session.add(
        ResumeVersion(
            job_id=uuid.UUID(state.job_id),
            plan=plan.model_dump(mode="json"),
            tex=tex,
            pdf_path=pdf_path,
            compile_error=compile_error,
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
