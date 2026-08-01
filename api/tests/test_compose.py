import json
import shutil
import subprocess
from pathlib import Path


def test_worker_applies_migrations_before_polling():
    compose_path = Path(__file__).parents[2] / "docker-compose.yml"
    compose = compose_path.read_text()
    worker = compose.split("  worker:", 1)[1].split("\n  web:", 1)[0]
    command = next(line for line in worker.splitlines() if line.strip().startswith("command:"))

    assert "alembic upgrade head" in command
    assert command.index("alembic upgrade head") < command.index("python -m app.worker")


def test_worker_environment_excludes_mcp_token_and_keeps_runtime_settings(tmp_path):
    compose_path = Path(__file__).parents[2] / "docker-compose.yml"
    rendered_compose = tmp_path / "docker-compose.yml"
    shutil.copy2(compose_path, rendered_compose)
    (tmp_path / ".env").write_text("""MCP_TOKEN=mcp-sentinel
ANTHROPIC_API_KEY=anthropic-sentinel
ANTHROPIC_MODEL=claude-test
VOYAGE_API_KEY=voyage-sentinel
EMBEDDING_MODEL=voyage-test
EMBED_DIM=123
FAKE_EMBEDDINGS=1
GITHUB_LIBRARY_REPO=github-repo-sentinel
GITHUB_TOKEN=github-token-sentinel
LANGFUSE_PUBLIC_KEY=langfuse-public-sentinel
LANGFUSE_SECRET_KEY=langfuse-secret-sentinel
LANGFUSE_HOST=https://langfuse.example
""")

    result = subprocess.run(
        ["docker", "compose", "-f", str(rendered_compose), "config", "--format", "json"],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )
    services = json.loads(result.stdout)["services"]
    api_environment = services["api"]["environment"]
    worker_environment = services["worker"]["environment"]

    assert api_environment["MCP_TOKEN"] == "mcp-sentinel"
    assert api_environment["LANGFUSE_PUBLIC_KEY"] == "langfuse-public-sentinel"
    assert api_environment["LANGFUSE_SECRET_KEY"] == "langfuse-secret-sentinel"
    assert api_environment["LANGFUSE_HOST"] == "https://langfuse.example"
    assert "MCP_TOKEN" not in worker_environment
    assert worker_environment == {
        "DATABASE_URL": "postgresql+psycopg://tailor:tailor@postgres:5432/tailor",
        "REDIS_URL": "redis://redis:6379/0",
        "ARTIFACTS_DIR": "/srv/artifacts",
        "ANTHROPIC_API_KEY": "anthropic-sentinel",
        "ANTHROPIC_MODEL": "claude-test",
        "VOYAGE_API_KEY": "voyage-sentinel",
        "EMBEDDING_MODEL": "voyage-test",
        "EMBED_DIM": "123",
        "FAKE_EMBEDDINGS": "1",
        "GITHUB_LIBRARY_REPO": "github-repo-sentinel",
        "GITHUB_TOKEN": "github-token-sentinel",
        "LANGFUSE_PUBLIC_KEY": "langfuse-public-sentinel",
        "LANGFUSE_SECRET_KEY": "langfuse-secret-sentinel",
        "LANGFUSE_HOST": "https://langfuse.example",
    }
