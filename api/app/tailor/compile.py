import shutil
import subprocess
import tempfile
from pathlib import Path

# Two passes: hyperref writes its outline file on the first and warns "Rerun to get outlines right".
PASSES = 2
COMPILE_TIMEOUT_SECONDS = 60
LOG_TAIL_CHARS = 2000


class CompileError(RuntimeError):
    """pdflatex did not produce a PDF. Carries the tail of the log so the failure is diagnosable."""


def _log_tail(log: Path) -> str:
    if not log.exists():
        return "no log was written"
    return log.read_text(errors="replace")[-LOG_TAIL_CHARS:]


def _compile_pdf(tex: str, out_dir: Path, name: str) -> Path:
    """Compile `tex` and return the path of the PDF written into `out_dir`.

    The build runs in a temporary directory and only the PDF is copied out, so the .aux, .log and
    .out intermediates never land next to a deliverable. `-no-shell-escape` is not optional: model
    authored content reaches this file, and \\write18 would otherwise be code execution in the
    worker container.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as raw_tmp:
        tmp = Path(raw_tmp)
        source = tmp / f"{name}.tex"
        source.write_text(tex)

        for _ in range(PASSES):
            try:
                result = subprocess.run(
                    [
                        "pdflatex",
                        "-interaction=nonstopmode",
                        "-halt-on-error",
                        "-no-shell-escape",
                        f"-output-directory={tmp}",
                        str(source),
                    ],
                    cwd=tmp,
                    capture_output=True,
                    timeout=COMPILE_TIMEOUT_SECONDS,
                    check=False,
                )
            except FileNotFoundError as exc:
                raise CompileError("pdflatex is not installed in this environment") from exc
            except subprocess.TimeoutExpired as exc:
                raise CompileError(
                    f"pdflatex did not finish within {COMPILE_TIMEOUT_SECONDS}s"
                ) from exc
            if result.returncode != 0:
                raise CompileError(_log_tail(tmp / f"{name}.log"))

        built = tmp / f"{name}.pdf"
        if not built.exists():
            raise CompileError(
                f"pdflatex exited cleanly but wrote no PDF. {_log_tail(tmp / f'{name}.log')}"
            )
        destination = out_dir / f"{name}.pdf"
        shutil.copyfile(built, destination)
        return destination


def compile_pdf(
    tex: str,
    out_dir: Path,
    name: str = "resume",
) -> Path:
    try:
        return _compile_pdf(tex, out_dir, name)
    except CompileError:
        raise
    except OSError as exc:
        raise CompileError(f"pdflatex operation failed: {exc}") from exc
