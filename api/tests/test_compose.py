from pathlib import Path


def test_worker_applies_migrations_before_polling():
    compose_path = Path(__file__).parents[2] / "docker-compose.yml"
    compose = compose_path.read_text()
    worker = compose.split("  worker:", 1)[1].split("\n  web:", 1)[0]
    command = next(line for line in worker.splitlines() if line.strip().startswith("command:"))

    assert "alembic upgrade head" in command
    assert command.index("alembic upgrade head") < command.index("python -m app.worker")
