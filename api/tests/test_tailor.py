import pytest
from sqlalchemy import select

from app.library.chunker import Chunk
from app.library.embedder import FakeEmbedder
from app.library.importer import sync_chunks
from app.library.search import SearchResult
from app.models import Job, LibraryEntry, Memory, ResumeVersion
from app.pipeline.deps import NodeDeps
from app.pipeline.events import Usage
from app.pipeline.nodes.tailor import _numeric_claims, tailor_node
from app.pipeline.state import (
    BulletPlan,
    JobState,
    ParsedJD,
    PlannedBullet,
    PlannedProject,
    PlannedRole,
)
from app.tailor.compile import CompileError

LATTICE = """## Projects
### Lattice - *TypeScript, Node.js*
*Mar 2026 - Present*
links: GitHub https://github.com/3-rt/lattice

Built an agent orchestration platform with a Thompson Sampling router and 240+ automated tests across relay, adapters and dashboard. Reached approximately 0.72 test R2.
"""
BMO = """## Experience
### Database Activity Monitoring Governance Analyst - BMO Financial Group (Toronto, ON)
*May 2026 - Aug 2026 · Financial Crimes Unit · BMO Scarborough Computer Centre*

**Title note:** the resume uses the functional title **"Cybersecurity Engineer"**.

*(Update: BMO end date changed to "Present".)*

Built 3 automated detection pipelines over database query logs, correlated 12 security events, and tagged roughly 800 databases with a config-as-code playbook. Pipeline flagged 17 operational events. Processed approximate 500 requests. Flagged greater than 20 alerts.
Pipeline monitored 19 runtime events. Policy capped 11 retries. Processed >=600 jobs. Allowed <=4 retries.
"""
SKILLS = """## Skills
- **Languages:** TypeScript, Python, C\\#
- **Backend:** FastAPI, Docker
"""
DRAFT_REPO = "## Overview\nAn unverified repository note about orchestration that must never be cited."


def _seed(session) -> dict[str, str]:
    sync_chunks(
        session,
        FakeEmbedder(),
        [
            Chunk("Lattice", LATTICE, "master.md#projects-lattice"),
            Chunk(
                "Cybersecurity Engineer",
                BMO,
                "master.md#experience-cybersecurity-engineer",
            ),
            Chunk("Skills", SKILLS, "master.md#skills"),
        ],
        source="master_md",
        verified=True,
        ref_prefix="master.md#",
    )
    sync_chunks(
        session,
        FakeEmbedder(),
        [Chunk("Overview", DRAFT_REPO, "o/r/README.md#overview")],
        source="github_repo",
        verified=False,
        ref_prefix="o/r/",
    )
    return {
        r.source_ref: str(r.id)
        for r in session.execute(select(LibraryEntry)).scalars().all()
    }


def _job(session) -> Job:
    job = Job(
        status="researched",
        run_status="running",
        current_stage="tailor",
        source_kind="text",
        source_value="raw jd",
    )
    session.add(job)
    session.flush()
    return job


def _state(job) -> JobState:
    return JobState(
        job_id=str(job.id),
        source_kind="text",
        source_value="raw jd",
        parsed=ParsedJD(
            company="Acme",
            role="Agent Infrastructure Engineer",
            requirements=["LangGraph", "Python"],
        ),
    )


def _deps(session, tmp_path) -> NodeDeps:
    return NodeDeps(
        llm=object(),
        session=session,
        embedder=FakeEmbedder(),
        artifacts_dir=tmp_path,
    )


def _plan(
    ids,
    *,
    project_bullet="Shipped a Thompson Sampling router across agent workflows",
    project_entry=None,
    role_bullet="Built 3 automated detection pipelines over database query logs",
):
    return BulletPlan(
        rationale="Lattice leads because the posting is agent infrastructure.",
        roles=[
            PlannedRole(
                title="Cybersecurity Engineer",
                org="BMO Financial Group",
                location="Toronto, ON",
                dates="May 2026 -- Present",
                bullets=[
                    PlannedBullet(
                        text=role_bullet,
                        entry_id=ids[
                            "master.md#experience-cybersecurity-engineer"
                        ],
                    )
                ],
            )
        ],
        projects=[
            PlannedProject(
                name="Lattice",
                stack="TypeScript, Node.js",
                dates="Mar 2026 -- Present",
                link="https://github.com/3-rt/lattice",
                bullets=[
                    PlannedBullet(
                        text=project_bullet,
                        entry_id=project_entry
                        or ids["master.md#projects-lattice"],
                    )
                ],
            )
        ],
        skills=["Languages: TypeScript, Python"],
    )


@pytest.fixture()
def patched(monkeypatch, tmp_path):
    """Pin both boundaries the node does not own: the model call and pdflatex."""
    calls = {}

    def set_plan(plan):
        def fake_extract(client, prompt, schema, **kw):
            calls["prompt"] = prompt
            calls["effort"] = kw.get("effort")
            return plan, Usage(
                input_tokens=10,
                output_tokens=5,
                cache_read_tokens=0,
                cache_write_tokens=0,
                web_searches=0,
            )

        monkeypatch.setattr("app.pipeline.nodes.tailor.extract", fake_extract)

    def fake_compile(tex, out_dir, name="resume"):
        out_dir.mkdir(parents=True, exist_ok=True)
        target = out_dir / f"{name}.pdf"
        target.write_bytes(b"%PDF-1.7 fake")
        calls["tex"] = tex
        return target

    monkeypatch.setattr("app.pipeline.nodes.tailor.compile_pdf", fake_compile)
    calls["set_plan"] = set_plan
    return calls


def test_tailor_node_produces_a_plan_and_a_stored_resume(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    state, usage = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None
    assert state.plan.projects[0].name == "Lattice"
    assert state.resume_pdf_path == f"{job.id}/resume-v1.pdf"
    assert usage.input_tokens == 10

    row = session.scalars(
        select(ResumeVersion).where(ResumeVersion.job_id == job.id)
    ).one()
    assert row.compile_error is None
    assert "\\resumeProjectHeading" in row.tex
    assert (
        row.plan["projects"][0]["bullets"][0]["entry_id"]
        == ids["master.md#projects-lattice"]
    )


def test_tailor_node_prompts_with_the_retrieved_entries(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert ids["master.md#projects-lattice"] in patched["prompt"]
    assert "Thompson Sampling" in patched["prompt"]
    assert patched["effort"] == "high", "a bullet plan is not a low-effort extraction"


def test_tailor_node_supplements_missing_required_categories(
    session,
    tmp_path,
    patched,
    monkeypatch,
):
    job = _job(session)
    ids = {
        "master.md#projects-lattice": "11111111-1111-1111-1111-111111111111",
        "master.md#experience-cybersecurity-engineer": (
            "22222222-2222-2222-2222-222222222222"
        ),
        "master.md#skills": "33333333-3333-3333-3333-333333333333",
    }
    project = SearchResult(
        entry_id=ids["master.md#projects-lattice"],
        source_ref="master.md#projects-lattice",
        title="Lattice",
        content=LATTICE,
        source="master_md",
        verified=True,
        score=1.0,
        category="projects",
    )
    experience = SearchResult(
        entry_id=ids["master.md#experience-cybersecurity-engineer"],
        source_ref="master.md#experience-cybersecurity-engineer",
        title="Cybersecurity Engineer",
        content=BMO,
        source="master_md",
        verified=True,
        score=1.0,
        category="experience",
    )
    skills = SearchResult(
        entry_id=ids["master.md#skills"],
        source_ref="master.md#skills",
        title="Skills",
        content=SKILLS,
        source="master_md",
        verified=True,
        score=1.0,
        category="skills",
    )
    calls = []

    def category_gap(
        session,
        embedder,
        query,
        *,
        k,
        verified_only,
        category=None,
    ):
        calls.append((query, category, k))
        if category is None:
            return [project]
        return {"experience": [experience], "skills": [skills]}.get(
            category,
            [],
        )

    monkeypatch.setattr(
        "app.pipeline.nodes.tailor.search_library",
        category_gap,
    )
    patched["set_plan"](_plan(ids))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None
    assert len(calls) == 3
    assert calls[1][1:] == ("experience", 3)
    assert calls[2][1:] == ("skills", 3)
    assert ids["master.md#experience-cybersecurity-engineer"] in patched["prompt"]
    assert ids["master.md#skills"] in patched["prompt"]


def test_tailor_node_fails_clearly_without_verified_skills(
    session,
    tmp_path,
    patched,
    monkeypatch,
):
    job = _job(session)
    ids = {
        "master.md#projects-lattice": "11111111-1111-1111-1111-111111111111",
        "master.md#experience-cybersecurity-engineer": (
            "22222222-2222-2222-2222-222222222222"
        ),
    }
    results = [
        SearchResult(
            entry_id=ids["master.md#projects-lattice"],
            source_ref="master.md#projects-lattice",
            title="Lattice",
            content=LATTICE,
            source="master_md",
            verified=True,
            score=1.0,
            category="projects",
        ),
        SearchResult(
            entry_id=ids["master.md#experience-cybersecurity-engineer"],
            source_ref="master.md#experience-cybersecurity-engineer",
            title="Cybersecurity Engineer",
            content=BMO,
            source="master_md",
            verified=True,
            score=1.0,
            category="experience",
        ),
    ]

    def no_skills(
        session,
        embedder,
        query,
        *,
        k,
        verified_only,
        category=None,
    ):
        return results if category is None else []

    monkeypatch.setattr(
        "app.pipeline.nodes.tailor.search_library",
        no_skills,
    )
    patched["set_plan"](_plan(ids))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "skills" in state.error


def test_tailor_node_derives_all_rendered_metadata_from_retrieved_entries(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    drafted = _plan(ids).model_copy(
        update={
            "roles": [
                PlannedRole(
                    title="Chief Astronaut",
                    org="Invented Bank",
                    location="Moon Base",
                    dates="2099",
                    bullets=_plan(ids).roles[0].bullets,
                )
            ],
            "projects": [
                PlannedProject(
                    name="Imaginary Product",
                    stack="Rust, Elixir",
                    dates="2099",
                    link="https://example.com/fake",
                    bullets=_plan(ids).projects[0].bullets,
                )
            ],
            "skills": [
                "Languages: Rust, Elixir",
                "Fabricated: Telepathy",
            ],
        }
    )
    patched["set_plan"](drafted)

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None
    assert state.plan.roles[0].model_dump(exclude={"bullets"}) == {
        "title": "Cybersecurity Engineer",
        "org": "BMO Financial Group",
        "location": "Toronto, ON",
        "dates": "May 2026 - Present",
    }
    assert state.plan.projects[0].model_dump(exclude={"bullets"}) == {
        "name": "Lattice",
        "stack": "TypeScript, Node.js",
        "dates": "Mar 2026 - Present",
        "link": "https://github.com/3-rt/lattice",
    }
    assert state.plan.skills == ["Languages: TypeScript, Python, C#"]
    assert any("Fabricated" in reason for reason in state.plan.dropped)


def test_tailor_node_uses_the_authoritative_title_not_a_source_alias(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    drafted = _plan(ids).model_copy(
        update={
            "roles": [
                PlannedRole(
                    title="Database Activity Monitoring Governance Analyst",
                    org="BMO Financial Group",
                    location="Toronto, ON",
                    dates="May 2026 - Aug 2026",
                    bullets=_plan(ids).roles[0].bullets,
                )
            ],
        }
    )
    patched["set_plan"](drafted)

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None
    assert state.plan.roles[0].title == "Cybersecurity Engineer"
    assert state.plan.roles[0].dates == "May 2026 - Present"


def test_tailor_node_never_offers_an_unverified_entry(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert ids["o/r/README.md#overview"] not in patched["prompt"]
    assert "must never be cited" not in patched["prompt"]


def test_tailor_node_drops_a_bullet_citing_an_unretrieved_entry(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(ids, project_entry="11111111-1111-1111-1111-111111111111")
    )

    state, usage = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor", "dropping the only project leaves nothing to render"
    assert "unknown entry" in state.error
    assert usage.input_tokens == 10, "post-model validation failures must still report billed usage"


def test_tailor_node_drops_a_bullet_with_an_invented_number(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet="Built 7 automated detection pipelines over query logs",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "7" in state.error


def test_tailor_node_drops_a_source_number_reassigned_to_another_claim(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet="Built 12 automated detection pipelines over query logs",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "numeric claims" in state.error
    assert "12" in state.error


def test_tailor_node_drops_a_number_moved_to_an_unrelated_owner(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet="ALTER SYSTEM pipeline flagged 12 events",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "numeric claims" in state.error
    assert "12" in state.error


@pytest.mark.parametrize(
    ("text", "qualifier"),
    [
        ("Processed approximate 500 requests", "approximate"),
        ("Flagged greater than 20 alerts", "lower-exclusive"),
        ("Processed >=600 jobs", "lower-inclusive"),
        ("Allowed <=4 retries", "upper-inclusive"),
        ("Reached ≈0.72 test R2", "approximate"),
        ("Processed >1 database", "lower-exclusive"),
        ("Maintained ≥99.9% uptime", "lower-inclusive"),
        ("Observed <5 failures", "upper-exclusive"),
        ("Allowed ≤10 retries", "upper-inclusive"),
    ],
)
def test_numeric_claims_preserve_word_and_symbolic_qualifiers(text, qualifier):
    assert _numeric_claims(text)[0].qualifier == qualifier


@pytest.mark.parametrize(
    "role_bullet",
    [
        "Processed 500 requests",
        "Flagged 20 alerts",
    ],
)
def test_tailor_node_drops_a_number_that_loses_a_word_qualifier(
    session,
    tmp_path,
    patched,
    role_bullet,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, role_bullet=role_bullet))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "numeric claims" in state.error


@pytest.mark.parametrize(
    "role_bullet",
    [
        "Processed 600 jobs",
        "Allowed 4 retries",
    ],
)
def test_tailor_node_drops_a_number_that_loses_an_ascii_bound(
    session,
    tmp_path,
    patched,
    role_bullet,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, role_bullet=role_bullet))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "numeric claims" in state.error


def test_tailor_node_drops_a_number_with_an_incompatible_relation(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet="Pipeline handled 17 operational events",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "numeric claims" in state.error


@pytest.mark.parametrize(
    "role_bullet",
    [
        "Monitored 19 runtime events",
        "Capped 11 retries",
    ],
)
def test_tailor_node_drops_an_unknown_relation_that_loses_its_owner(
    session,
    tmp_path,
    patched,
    role_bullet,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, role_bullet=role_bullet))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "numeric claims" in state.error


@pytest.mark.parametrize(
    "role_bullet",
    [
        "Pipeline monitored 19 runtime events",
        "Policy capped 11 retries",
    ],
)
def test_tailor_node_keeps_unknown_relations_with_complete_context(
    session,
    tmp_path,
    patched,
    role_bullet,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids, role_bullet=role_bullet))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None


def test_tailor_node_drops_a_number_that_loses_its_owner(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet="Flagged 17 operational events",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "numeric claims" in state.error


def test_tailor_node_keeps_a_number_with_its_relation_and_owner(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet="Pipeline flagged 17 operational events",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None


def test_tailor_node_drops_an_approximation_rendered_as_exact(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            project_bullet="Reached 0.72 test R2",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "0.72" in state.error


def test_tailor_node_drops_a_number_that_loses_its_qualifier(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet="Tagged 800 databases with a config-as-code playbook",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "800 databases" in state.error


def test_tailor_node_keeps_a_number_the_source_entry_contains(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            project_bullet=(
                "Built an agent orchestration platform with a Thompson "
                "Sampling router and 240+ automated tests"
            ),
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None
    assert state.plan.dropped == []


def test_tailor_node_accepts_an_approximate_number_from_the_source(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            role_bullet=(
                "Tagged about 800 databases with a config-as-code playbook"
            ),
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None


def test_tailor_node_ships_the_tex_when_the_compile_fails(
    session,
    tmp_path,
    patched,
    monkeypatch,
):
    """Spec section 5: a LaTeX failure flags for manual compilation, it does not fail the run."""
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))

    def broken(tex, out_dir, name="resume"):
        raise CompileError("! Undefined control sequence.")

    monkeypatch.setattr("app.pipeline.nodes.tailor.compile_pdf", broken)
    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node is None, "the run continues to drafting"
    assert state.resume_pdf_path is None
    assert "Undefined control sequence" in state.resume_compile_error

    row = session.scalars(
        select(ResumeVersion).where(ResumeVersion.job_id == job.id)
    ).one()
    assert row.tex
    assert row.pdf_path is None


def test_tailor_node_records_a_model_failure_on_state(
    session,
    tmp_path,
    patched,
    monkeypatch,
):
    _seed(session)
    job = _job(session)

    def boom(*a, **kw):
        raise RuntimeError("429 from the model")

    monkeypatch.setattr("app.pipeline.nodes.tailor.extract", boom)
    state, usage = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "429" in state.error
    assert usage == Usage.zero()


def test_tailor_node_fails_when_the_library_has_nothing_verified(
    session,
    tmp_path,
    patched,
):
    job = _job(session)
    patched["set_plan"](BulletPlan(rationale="empty"))

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.failed_node == "tailor"
    assert "no verified library entries" in state.error


def test_tailor_node_requires_a_parsed_jd(session, tmp_path):
    job = _job(session)
    bare = JobState(job_id=str(job.id), source_kind="text", source_value="jd")
    with pytest.raises(ValueError, match="parsed JD"):
        tailor_node(bare, _deps(session, tmp_path))


def test_tailor_rerun_keeps_numbered_resume_versions(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    job = _job(session)
    patched["set_plan"](_plan(ids))
    state = _state(job)

    first, _ = tailor_node(state, _deps(session, tmp_path))
    session.commit()
    patched["set_plan"](_plan(ids))
    rerun = first.model_copy(
        update={
            "plan": None,
            "resume_pdf_path": None,
            "resume_compile_error": None,
            "answers": None,
        }
    )
    tailor_node(rerun, _deps(session, tmp_path))
    session.commit()

    rows = session.scalars(
        select(ResumeVersion)
        .where(ResumeVersion.job_id == job.id)
        .order_by(ResumeVersion.version)
    ).all()
    assert [row.version for row in rows] == [1, 2]
    assert [row.pdf_path for row in rows] == [
        f"{job.id}/resume-v1.pdf",
        f"{job.id}/resume-v2.pdf",
    ]


def _memory(session, content, *, type="voice_rule", scope="global"):
    memory = Memory(
        type=type,
        scope=scope,
        content=content,
        embedding=FakeEmbedder().embed([content])[0],
    )
    session.add(memory)
    session.flush()
    return memory


def test_tailor_prompt_carries_memories_and_records_them(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    memory = _memory(
        session,
        "Put infrastructure work before frontend work.",
        type="preference",
    )
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert "Put infrastructure work before frontend work." in patched["prompt"]
    assert "[preference]" in patched["prompt"]
    assert "never be cited" in patched["prompt"]

    stored = session.scalars(select(ResumeVersion)).one()
    assert stored.applied_memory_ids == [str(memory.id)]


def test_tailor_prompt_and_attribution_exclude_fact_memories(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    preference = _memory(
        session,
        "Put infrastructure work before frontend work.",
        type="preference",
    )
    _memory(
        session,
        "Basil led the unverified Atlas launch.",
        type="fact",
    )
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert "Put infrastructure work before frontend work." in patched["prompt"]
    assert "unverified Atlas launch" not in patched["prompt"]
    assert session.scalars(select(ResumeVersion)).one().applied_memory_ids == [
        str(preference.id)
    ]


def test_a_memory_cannot_license_a_number_the_entry_lacks(
    session,
    tmp_path,
    patched,
):
    """The numeric guard is unchanged by memory retrieval: an invented metric is still dropped."""
    ids = _seed(session)
    _memory(
        session,
        "The router served 900 requests per second.",
        type="fact",
    )
    job = _job(session)
    patched["set_plan"](
        _plan(
            ids,
            project_bullet="Shipped a router that served 900 requests per second",
        )
    )

    state, _ = tailor_node(_state(job), _deps(session, tmp_path))

    assert state.plan is not None
    assert state.plan.projects == []
    assert any("900" in reason for reason in state.plan.dropped)


def test_a_memory_scoped_to_another_company_never_reaches_the_tailor_prompt(
    session,
    tmp_path,
    patched,
):
    ids = _seed(session)
    _memory(session, "Mention the Globex pilot.", scope="company:Globex")
    job = _job(session)
    patched["set_plan"](_plan(ids))

    tailor_node(_state(job), _deps(session, tmp_path))

    assert "Globex" not in patched["prompt"]
    assert session.scalars(select(ResumeVersion)).one().applied_memory_ids == []
