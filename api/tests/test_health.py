import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.db import get_session
from app.main import app
from app.queue import get_redis


def test_health():
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_liveness_touches_no_dependency():
    """The ALB kills a task whose liveness probe fails, so liveness must not consult a dependency.

    `app` here is the module-level instance with no dependency overrides and no database reachable
    from this test's perspective, which is exactly the point: it still answers 200.
    """
    client = TestClient(app)
    assert client.get("/health").status_code == 200


@pytest.fixture()
def artifacts_dir(tmp_path, monkeypatch):
    target = tmp_path / "artifacts"
    monkeypatch.setattr(settings, "artifacts_dir", str(target))
    return target


def test_readiness_passes_when_database_redis_and_artifacts_all_work(
    client, artifacts_dir
):
    resp = client.get("/health/ready")

    assert resp.status_code == 200
    assert resp.json() == {"status": "ready"}
    # Readiness creates the directory if it is missing, which is what a fresh EFS mount looks like.
    assert artifacts_dir.is_dir()


def test_readiness_reports_not_ready_when_the_database_is_unreachable(
    client, artifacts_dir
):
    class DeadSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError(
                "connection to server at tailor-db.abc123.ca-central-1.rds.amazonaws.com "
                "port 5432 failed: password authentication failed for user 'tailor'"
            )

    client.app.dependency_overrides[get_session] = lambda: DeadSession()
    resp = client.get("/health/ready")

    assert resp.status_code == 503
    body = resp.json()
    assert body["status"] == "not_ready"
    assert body["failed"] == ["database"]

    # The failing component may be named; the reason may not. A readiness endpoint is reachable by
    # anything that can route to the task, so leaking the RDS hostname or a credential error through
    # it would hand an attacker the topology for free.
    text = resp.text
    assert "rds.amazonaws.com" not in text
    assert "password" not in text
    assert "5432" not in text


def test_readiness_reports_not_ready_when_redis_is_unreachable(client, artifacts_dir):
    class DeadRedis:
        def ping(self):
            raise ConnectionError("Error 111 connecting to tailor-redis:6379.")

    client.app.dependency_overrides[get_redis] = lambda: DeadRedis()
    resp = client.get("/health/ready")

    assert resp.status_code == 503
    assert resp.json()["failed"] == ["redis"]
    assert "6379" not in resp.text


def test_readiness_reports_not_ready_when_artifacts_are_not_writable(
    client, tmp_path, monkeypatch
):
    # A file where the directory should be: mkdir raises, which is what a missing or misconfigured
    # EFS mount degrades to.
    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    monkeypatch.setattr(settings, "artifacts_dir", str(blocker / "artifacts"))

    resp = client.get("/health/ready")

    assert resp.status_code == 503
    assert resp.json()["failed"] == ["artifacts"]


def test_readiness_names_every_failed_component_not_just_the_first(
    client, tmp_path, monkeypatch
):
    class DeadSession:
        def execute(self, *_args, **_kwargs):
            raise RuntimeError("down")

    class DeadRedis:
        def ping(self):
            raise ConnectionError("down")

    blocker = tmp_path / "blocker"
    blocker.write_text("not a directory")
    monkeypatch.setattr(settings, "artifacts_dir", str(blocker / "artifacts"))
    client.app.dependency_overrides[get_session] = lambda: DeadSession()
    client.app.dependency_overrides[get_redis] = lambda: DeadRedis()

    resp = client.get("/health/ready")

    assert resp.status_code == 503
    # Reporting all three turns one CloudWatch line into a diagnosis instead of three deploys.
    assert resp.json()["failed"] == ["database", "redis", "artifacts"]
