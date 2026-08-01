import ast
import pathlib

APP = pathlib.Path(__file__).resolve().parents[1] / "app"


def _imports(path: pathlib.Path) -> set[str]:
    tree = ast.parse(path.read_text())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
    return found


def _modules(*relative: str) -> list[pathlib.Path]:
    paths: list[pathlib.Path] = []
    for part in relative:
        paths.extend(sorted((APP / part).rglob("*.py")))
    return paths


def test_the_pipeline_never_imports_the_eval_harness():
    """Spec section 5: judge and eval failures are advisory and never block drafting.

    A one-way dependency is what makes that structural. The moment a node imports the harness, an
    eval bug can take down a real application run.
    """
    offenders = [
        path.relative_to(APP).as_posix()
        for path in _modules("pipeline", "memory", "library", "routes", "mcp")
        if any(name.startswith("app.evals") for name in _imports(path))
    ]
    assert offenders == [], f"these modules import app.evals: {offenders}"


def test_the_eval_harness_never_imports_the_web_or_route_layer():
    """The harness must exercise the same internals the product uses, not the HTTP surface."""
    offenders = [
        path.relative_to(APP).as_posix()
        for path in _modules("evals")
        if any(name.startswith(("app.routes", "app.main")) for name in _imports(path))
    ]
    assert offenders == [], f"these eval modules import the route layer: {offenders}"


def test_only_the_eval_harness_may_pass_a_non_default_search_mode():
    """A generation path that quietly dropped to vector-only would change what gets cited without
    anyone measuring it.

    Matched on the call site rather than on the text `mode=`, because draft.py legitimately calls
    model_dump(mode="json") and a substring check would flag it forever.
    """
    offenders = []
    for path in _modules("pipeline", "memory", "routes", "mcp"):
        for node in ast.walk(ast.parse(path.read_text())):
            if not isinstance(node, ast.Call):
                continue
            name = getattr(node.func, "id", None) or getattr(node.func, "attr", None)
            if name == "search_library" and any(kw.arg == "mode" for kw in node.keywords):
                offenders.append(path.relative_to(APP).as_posix())
    assert offenders == [], f"these modules pass a search mode: {offenders}"


def test_the_tracing_module_is_importable_without_langfuse_configured():
    from app import tracing

    tracing.reset_tracing()
    assert tracing.tracing_enabled() is False
