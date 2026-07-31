import shutil

import pytest

from app.tailor.compile import CompileError, compile_pdf

requires_pdflatex = pytest.mark.skipif(
    shutil.which("pdflatex") is None,
    reason="pdflatex is not installed here",
)

MINIMAL = r"""
\documentclass{article}
\begin{document}
Hello from a compiled resume.
\end{document}
"""


@requires_pdflatex
def test_compile_writes_a_pdf(tmp_path):
    out = compile_pdf(MINIMAL, tmp_path)
    assert out.exists()
    assert out.read_bytes().startswith(b"%PDF")
    assert out.parent == tmp_path


@requires_pdflatex
def test_compile_creates_the_output_directory(tmp_path):
    target = tmp_path / "job-1"
    out = compile_pdf(MINIMAL, target)
    assert out.parent == target


@requires_pdflatex
def test_compile_raises_with_the_log_tail_on_a_broken_document(tmp_path):
    with pytest.raises(CompileError) as excinfo:
        compile_pdf(
            r"\documentclass{article}\begin{document}\undefinedmacro\end{document}",
            tmp_path,
        )
    assert "Undefined control sequence" in str(excinfo.value)


@requires_pdflatex
def test_compile_leaves_no_intermediates_next_to_the_pdf(tmp_path):
    compile_pdf(MINIMAL, tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["resume.pdf"]


@requires_pdflatex
def test_compile_renders_the_real_template(tmp_path):
    """The vendored template uses pdfTeX primitives, so this is the check that the toolchain fits."""
    from app.pipeline.state import (
        BulletPlan,
        PlannedBullet,
        PlannedProject,
        PlannedRole,
    )
    from app.tailor.render import render_resume

    plan = BulletPlan(
        rationale="check",
        roles=[
            PlannedRole(
                title="Engineer",
                org="Acme",
                location="Toronto, ON",
                dates="2026",
                bullets=[
                    PlannedBullet(
                        text="Cut p99 latency 40% with a queue rewrite",
                        entry_id="e1",
                    )
                ],
            )
        ],
        projects=[
            PlannedProject(
                name="Lattice",
                stack="TypeScript",
                dates="2026",
                link="https://github.com/3-rt/lattice",
                bullets=[
                    PlannedBullet(
                        text="Shipped a Thompson Sampling router",
                        entry_id="e2",
                    )
                ],
            )
        ],
        skills=["Languages: TypeScript, Python"],
    )
    out = compile_pdf(render_resume(plan), tmp_path)
    assert out.stat().st_size > 10_000


def test_compile_normalises_operational_failures(tmp_path, monkeypatch):
    def denied():
        raise PermissionError("temporary directory denied")

    monkeypatch.setattr(
        "app.tailor.compile.tempfile.TemporaryDirectory",
        denied,
    )

    with pytest.raises(CompileError, match="temporary directory denied"):
        compile_pdf(MINIMAL, tmp_path)
