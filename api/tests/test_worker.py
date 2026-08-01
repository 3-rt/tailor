import pytest

from app import worker


class _Session:
    def __enter__(self):
        return object()

    def __exit__(self, exc_type, exc, traceback):
        return False


def test_worker_configures_tracing_and_flushes_after_completed_work(monkeypatch):
    configured = []
    flushed = []
    attempts = []

    def process_one(*args):
        attempts.append(True)
        if len(attempts) == 1:
            return True
        raise SystemExit

    monkeypatch.setattr(worker, "SessionLocal", _Session)
    monkeypatch.setattr(worker, "get_redis", object)
    monkeypatch.setattr(worker, "get_client", object)
    monkeypatch.setattr(worker, "get_embedder", object)
    monkeypatch.setattr(worker, "recover_pending", lambda redis: 0)
    monkeypatch.setattr(worker, "recover_orphans", lambda session: 0)
    monkeypatch.setattr(worker, "process_one", process_one)
    monkeypatch.setattr(
        worker,
        "configure_tracing",
        lambda: configured.append(True),
        raising=False,
    )
    monkeypatch.setattr(
        worker,
        "tracing_enabled",
        lambda: True,
        raising=False,
    )
    monkeypatch.setattr(
        worker,
        "flush_tracing",
        lambda: flushed.append(True),
        raising=False,
    )

    with pytest.raises(SystemExit):
        worker.main()

    assert configured == [True]
    assert flushed == [True]


def test_worker_flushes_tracing_after_failed_work(monkeypatch):
    flushed = []
    attempts = []

    def process_one(*args):
        attempts.append(True)
        if len(attempts) == 1:
            raise RuntimeError("pipeline failed")
        raise SystemExit

    monkeypatch.setattr(worker, "SessionLocal", _Session)
    monkeypatch.setattr(worker, "get_redis", object)
    monkeypatch.setattr(worker, "get_client", object)
    monkeypatch.setattr(worker, "get_embedder", object)
    monkeypatch.setattr(worker, "recover_pending", lambda redis: 0)
    monkeypatch.setattr(worker, "recover_orphans", lambda session: 0)
    monkeypatch.setattr(worker, "process_one", process_one)
    monkeypatch.setattr(worker, "configure_tracing", lambda: None)
    monkeypatch.setattr(worker, "tracing_enabled", lambda: True)
    monkeypatch.setattr(worker, "flush_tracing", lambda: flushed.append(True))
    monkeypatch.setattr(worker.time, "sleep", lambda seconds: None)

    with pytest.raises(SystemExit):
        worker.main()

    assert flushed == [True]
