import pytest

from app.pipeline.state import BulletPlan, PlannedBullet, PlannedProject, PlannedRole
from app.tailor.render import latex_escape, render_resume


def _plan(**kw) -> BulletPlan:
    base = {
        "rationale": "Lattice leads because the posting is agent tooling.",
        "roles": [
            PlannedRole(
                title="Cybersecurity Engineer",
                org="BMO Financial Group",
                location="Toronto, ON",
                dates="May 2026 -- Present",
                bullets=[
                    PlannedBullet(
                        text="Built 3 detection pipelines over query logs",
                        entry_id="e1",
                    )
                ],
            )
        ],
        "projects": [
            PlannedProject(
                name="Lattice",
                stack="TypeScript, Node.js, React",
                dates="Mar 2026 -- Present",
                link="https://github.com/3-rt/lattice",
                bullets=[
                    PlannedBullet(
                        text="Shipped a Thompson Sampling router",
                        entry_id="e2",
                    )
                ],
            )
        ],
        "skills": ["Languages: TypeScript, Python", "Backend: FastAPI, Docker"],
    }
    return BulletPlan(**{**base, **kw})


def test_escape_neutralises_every_latex_special():
    assert latex_escape("100% & $5 #1 a_b {x} ~y ^z") == (
        r"100\% \& \$5 \#1 a\_b \{x\} \textasciitilde{}y \textasciicircum{}z"
    )


def test_escape_does_not_double_escape_a_backslash():
    assert latex_escape("a\\b") == r"a\textbackslash{}b"


def test_escape_normalises_characters_pdftex_cannot_render():
    escaped = latex_escape("Café \U0001f680 \u2192 20\u00d7 faster")
    assert escaped == r"Cafe ? -\textgreater{} 20x faster"
    assert escaped.isascii()


def test_escape_preserves_known_corpus_qualifiers_and_separators():
    escaped = latex_escape("≈500 events · ≤10 retries · ≥99.9% uptime")
    assert escaped == (
        r"\textasciitilde{}500 events - \textless{}=10 retries - "
        r"\textgreater{}=99.9\% uptime"
    )


def test_escape_renders_ascii_bounds_with_text_mode_commands():
    assert latex_escape("<5 failures and >3 retries") == (
        r"\textless{}5 failures and \textgreater{}3 retries"
    )


def test_escape_collapses_paragraphs_inside_short_latex_commands():
    assert latex_escape("First claim.\n\nSecond claim.") == (
        "First claim. Second claim."
    )


def test_percent_in_a_bullet_cannot_comment_out_the_rest_of_the_line():
    plan = _plan(
        roles=[
            PlannedRole(
                title="Engineer",
                org="Acme",
                location="Toronto, ON",
                dates="2026",
                bullets=[
                    PlannedBullet(
                        text="Cut latency 40% while keeping the tail flat",
                        entry_id="e1",
                    )
                ],
            )
        ]
    )
    tex = render_resume(plan)
    assert r"40\% while keeping the tail flat" in tex


def test_render_fills_all_three_markers():
    tex = render_resume(_plan())
    assert "%%EXPERIENCE%%" not in tex
    assert "%%PROJECTS%%" not in tex
    assert "%%SKILLS%%" not in tex


def test_render_keeps_the_fixed_header_and_education():
    tex = render_resume(_plan())
    assert "\\section{Education}" in tex
    assert "University of Illinois Urbana-Champaign" in tex
    assert "\\pdfgentounicode=1" in tex, "the ATS unicode mapping must survive templating"


def test_render_emits_role_and_project_blocks():
    tex = render_resume(_plan())
    assert "\\resumeSubheading" in tex
    assert "{Cybersecurity Engineer}{May 2026 -- Present}" in tex
    assert "{BMO Financial Group}{Toronto, ON}" in tex
    assert "\\resumeProjectHeading" in tex
    assert "\\textbf{Lattice}" in tex
    assert "\\href{https://github.com/3-rt/lattice}{GitHub}" in tex


def test_render_drops_an_unsafe_link_rather_than_breaking_the_compile():
    plan = _plan(
        projects=[
            PlannedProject(
                name="Archie",
                stack="React",
                dates="2026",
                link="javascript:alert(1)",
                bullets=[
                    PlannedBullet(
                        text="Built a voice-first co-builder",
                        entry_id="e2",
                    )
                ],
            )
        ]
    )
    tex = render_resume(plan)
    assert "javascript:" not in tex
    assert "\\textbf{Archie}" in tex


def test_render_splits_a_skills_line_into_label_and_value():
    tex = render_resume(_plan())
    assert "\\textbf{Languages}{: TypeScript, Python}" in tex


def test_render_skips_an_entry_left_with_no_bullets():
    plan = _plan(
        projects=[
            PlannedProject(name="Empty", stack="x", dates="2026", bullets=[]),
            PlannedProject(
                name="Lattice",
                stack="TypeScript",
                dates="2026",
                bullets=[
                    PlannedBullet(
                        text="Shipped a router",
                        entry_id="e2",
                    )
                ],
            ),
        ]
    )
    tex = render_resume(plan)
    assert "\\textbf{Empty}" not in tex
    assert "\\textbf{Lattice}" in tex


def test_render_refuses_a_plan_with_no_usable_entries():
    """An empty itemize is a LaTeX error, so this has to fail here with a readable message."""
    with pytest.raises(ValueError, match="no usable"):
        render_resume(_plan(projects=[]))


def test_render_refuses_a_plan_with_no_grounded_skills():
    with pytest.raises(ValueError, match="skills"):
        render_resume(_plan(skills=[]))
