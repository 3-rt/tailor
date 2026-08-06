import pytest
import redis as redis_lib
from sqlalchemy import select

from app import queue as queue_module
from app.jobs import work_payload
from app.library.embedder import FakeEmbedder
from app.models import Event, Job
from app.pipeline.deps import NodeDeps
from app.pipeline.state import JobState
from app.queue import (
    BLOCK_SECONDS,
    QUEUE_KEY,
    claim,
    decode_work,
    dequeue,
    enqueue_raw,
    get_redis,
    process_one,
    recover_orphans,
)


class FakeRedis:
    """Minimal list-backed stand-in for the two redis commands the queue uses."""

    def __init__(self):
        self.lists: dict[str, list[str]] = {}

    def lpush(self, key, value):
        self.lists.setdefault(key, []).insert(0, value)

    def blmove(self, source, destination, timeout=0, src="LEFT", dest="RIGHT"):
        items = self.lists.get(source) or []
        if not items:
            return None
        value = items.pop() if src == "RIGHT" else items.pop(0)
        target = self.lists.setdefault(destination, [])
        target.append(value) if dest == "RIGHT" else target.insert(0, value)
        return value

    def lmove(self, source, destination, src="LEFT", dest="RIGHT"):
        return self.blmove(source, destination, src=src, dest=dest)

    def lrem(self, key, count, value):
        items = self.lists.get(key) or []
        if value not in items:
            return 0
        items.remove(value)
        return 1


def _job(session, status="saved", run_status="queued", current_stage=None) -> Job:
    job = Job(
        status=status,
        run_status=run_status,
        current_stage=current_stage,
        source_kind="text",
        source_value="raw jd",
    )
    session.add(job)
    session.flush()
    return job


def test_enqueue_raw_then_dequeue_round_trips():
    redis = FakeRedis()
    enqueue_raw(redis, "job-1")
    enqueue_raw(redis, "job-2")

    assert dequeue(redis) == "job-1", "the queue must be FIFO"
    queue_module.acknowledge(redis, "job-1")
    assert dequeue(redis) == "job-2"
    queue_module.acknowledge(redis, "job-2")
    assert dequeue(redis) is None


def test_dequeue_keeps_the_job_recoverable_until_acknowledged():
    redis = FakeRedis()
    enqueue_raw(redis, "job-1")

    assert dequeue(redis) == "job-1"
    assert redis.lists[QUEUE_KEY] == []
    assert redis.lists[queue_module.PROCESSING_KEY] == ["job-1"]

    assert queue_module.recover_pending(redis) == 1
    assert redis.lists[queue_module.PROCESSING_KEY] == []
    assert redis.lists[QUEUE_KEY] == ["job-1"]


def test_enqueue_raw_writes_to_the_shared_key():
    redis = FakeRedis()
    enqueue_raw(redis, "job-1")
    assert redis.lists[QUEUE_KEY] == ["job-1"]


def test_the_socket_read_timeout_outlasts_the_blocking_pop():
    """redis-py 8 defaults socket_timeout to 5s, which is exactly how long brpop blocks.

    Left alone, the socket read times out before the server answers an empty queue and the worker
    crashes once per poll. Constructing the client does not connect, so this stays offline.
    """
    client = get_redis()
    socket_timeout = client.connection_pool.connection_kwargs["socket_timeout"]
    assert socket_timeout > BLOCK_SECONDS


def test_dequeue_treats_a_socket_read_timeout_as_an_empty_queue():
    """A read timeout during a blocking pop means nothing was popped, not that the worker should die."""

    class TimingOutRedis:
        def blmove(self, source, destination, timeout=0, src="LEFT", dest="RIGHT"):
            raise redis_lib.TimeoutError("Timeout reading from socket")

    assert dequeue(TimingOutRedis()) is None


def test_claim_takes_a_queued_run_without_touching_the_board(session):
    job = _job(session, status="in_review")
    claimed = claim(session, str(job.id))
    session.commit()

    assert claimed is not None
    assert claimed.run_status == "running"
    assert claimed.current_stage is None
    assert claimed.status == "in_review", "claiming a run is not application progress"


def test_claim_returns_none_for_an_already_running_job(session):
    """A duplicate queue entry must not start a second run of the same job."""
    job = _job(session, run_status="running")
    assert claim(session, str(job.id)) is None


def test_claim_returns_none_for_a_run_nobody_queued(session):
    """Only an explicit enqueue makes a run claimable, whatever the board says."""
    assert claim(session, str(_job(session, run_status="idle").id)) is None
    assert claim(session, str(_job(session, run_status="failed").id)) is None
    assert claim(session, str(_job(session, run_status="completed").id)) is None


def test_claim_allows_retrying_a_failed_run_once_it_is_requeued(session):
    job = _job(session, run_status="failed")
    job.run_status = "queued"
    session.flush()
    assert claim(session, str(job.id)) is not None


def test_claim_returns_none_for_an_unknown_job(session):
    assert claim(session, "11111111-1111-1111-1111-111111111111") is None


def test_the_shared_redis_client_is_built_once():
    """The API resolves this per request, and from_url builds a fresh connection pool every call."""
    assert get_redis() is get_redis()


def test_recover_orphans_releases_runs_a_dead_worker_left_in_flight(session):
    """A SIGKILL skips process_one's handler, and claim() would reject those rows forever."""
    early = _job(session, status="saved", run_status="running", current_stage="ingest")
    late = _job(session, status="researched", run_status="running", current_stage="draft")
    session.commit()

    assert recover_orphans(session) == 2

    session.expire_all()
    assert session.get(Job, early.id).run_status == "failed"
    assert session.get(Job, late.id).run_status == "failed"
    assert session.get(Job, early.id).status == "saved", "recovery must not move the board"
    assert session.get(Job, late.id).status == "researched"


def test_recover_orphans_leaves_runs_that_were_not_running(session):
    """Only a running lifecycle is a leftover; a queued or finished run belongs where it is."""
    queued = _job(session, run_status="queued")
    completed = _job(session, status="drafted", run_status="completed")
    failed = _job(session, run_status="failed")
    session.commit()

    assert recover_orphans(session) == 0

    session.expire_all()
    assert session.get(Job, queued.id).run_status == "queued"
    assert session.get(Job, completed.id).run_status == "completed"
    assert session.get(Job, failed.id).run_status == "failed"


def test_recover_orphans_records_a_terminal_event_naming_the_stage(session):
    """A stream still open on the stranded run has to see it end rather than wait for the timeout."""
    job = _job(session, run_status="running", current_stage="tailor")
    session.commit()

    recover_orphans(session)

    session.expire_all()
    events = session.scalars(select(Event).where(Event.job_id == job.id)).all()
    assert [(e.type, e.node) for e in events] == [("run.failed", "tailor")]


def test_process_one_runs_the_pipeline_for_a_queued_job(session, monkeypatch):
    ran = []

    def fake_run(sess, job, deps):
        ran.append(job.id)
        return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)

    monkeypatch.setattr("app.queue.run_pipeline", fake_run)
    job = _job(session)
    redis = FakeRedis()
    enqueue_raw(redis, str(job.id))

    assert process_one(session, redis, object(), FakeEmbedder()) is True
    assert ran == [job.id]
    assert redis.lists[queue_module.PROCESSING_KEY] == []


def test_process_one_returns_false_on_an_empty_queue(session):
    assert process_one(session, FakeRedis(), object(), FakeEmbedder()) is False


def test_process_one_marks_the_job_failed_when_the_pipeline_raises(session, monkeypatch):
    def boom(sess, job, deps):
        raise RuntimeError("worker blew up")

    monkeypatch.setattr("app.queue.run_pipeline", boom)
    job = _job(session)
    redis = FakeRedis()
    enqueue_raw(redis, str(job.id))

    with pytest.raises(RuntimeError):
        process_one(session, redis, object(), FakeEmbedder())

    assert redis.lists[queue_module.PROCESSING_KEY] == []
    session.rollback()
    session.expire_all()
    stuck = session.get(Job, job.id)
    assert stuck.run_status == "failed", "a crashed run must not leave the job stuck in running"
    assert stuck.status == "saved", "a crash is not application progress"


def test_process_one_hands_the_nodes_a_complete_deps_object(session, monkeypatch):
    """Tailor and draft need a session, an embedder and an artifacts dir, not just a model client."""
    seen = {}

    def capture(sess, job, deps):
        seen["deps"] = deps
        return JobState(
            job_id=str(job.id),
            source_kind=job.source_kind,
            source_value=job.source_value,
        )

    monkeypatch.setattr("app.queue.run_pipeline", capture)
    job = _job(session)
    redis = FakeRedis()
    enqueue_raw(redis, str(job.id))
    embedder = FakeEmbedder()

    process_one(session, redis, object(), embedder)

    deps = seen["deps"]
    assert isinstance(deps, NodeDeps)
    assert deps.session is session
    assert deps.embedder is embedder
    assert deps.artifacts_dir is not None
    assert deps.require_retrieval() == (session, embedder, deps.artifacts_dir)


def test_decode_work_reads_a_tagged_item():
    item = decode_work('{"id":"job-1","kind":"memory"}')
    assert (item.kind, item.id) == ("memory", "job-1")
    assert item.raw == '{"id":"job-1","kind":"memory"}'


def test_decode_work_accepts_a_pre_day_4_bare_job_id():
    """Items queued before tagging existed are plain UUIDs and must still run the pipeline."""
    item = decode_work("11111111-1111-1111-1111-111111111111")
    assert (item.kind, item.id) == (
        "pipeline",
        "11111111-1111-1111-1111-111111111111",
    )


def test_decode_work_rejects_an_unknown_kind():
    with pytest.raises(ValueError):
        decode_work('{"id":"job-1","kind":"delete-everything"}')
    with pytest.raises(ValueError):
        decode_work("[1, 2]")


def test_process_one_acknowledges_the_byte_identical_tagged_item(session, monkeypatch):
    """The processing list is keyed by the raw string, so the decoded id must not be acked."""
    monkeypatch.setattr(
        "app.queue.run_pipeline",
        lambda sess, job, deps: JobState(
            job_id=str(job.id),
            source_kind=job.source_kind,
            source_value=job.source_value,
        ),
    )
    job = _job(session)
    redis = FakeRedis()
    enqueue_raw(redis, work_payload("pipeline", str(job.id)))

    assert process_one(session, redis, object(), FakeEmbedder()) is True
    assert redis.lists[queue_module.PROCESSING_KEY] == []


def test_process_one_dispatches_a_memory_work_item(
    session,
    monkeypatch,
):
    seen = []

    def fake_process_memory(
        worker_session,
        edit_id,
        llm_client,
        embedder,
    ):
        seen.append((worker_session, edit_id, llm_client, embedder))
        return True

    monkeypatch.setattr(
        queue_module,
        "process_memory",
        fake_process_memory,
    )
    redis = FakeRedis()
    llm_client = object()
    embedder = FakeEmbedder()
    queue_module.enqueue_raw(
        redis,
        work_payload("memory", "edit-1"),
    )

    assert process_one(
        session,
        redis,
        llm_client,
        embedder,
    ) is True
    assert seen == [(session, "edit-1", llm_client, embedder)]
    assert redis.lists[queue_module.PROCESSING_KEY] == []


def test_process_one_drops_an_item_nothing_can_route(session):
    """An undecodable item would otherwise be recovered and retried forever."""
    redis = FakeRedis()
    queue_module.enqueue_raw(redis, '{"kind":"nonsense","id":"x"}')

    assert process_one(session, redis, object(), FakeEmbedder()) is False
    assert redis.lists[queue_module.PROCESSING_KEY] == []


def test_a_tls_redis_url_builds_a_verifying_ssl_connection(monkeypatch):
    """ElastiCache runs with in-transit encryption, so production is the first place `rediss://`
    is ever exercised: Compose uses plain `redis://` and nothing else covers this path.

    Pins two things a future "just make it connect" fix would quietly undo: certificates are
    verified, and the hostname is checked. ElastiCache presents an Amazon-issued certificate, so
    verification succeeds without any custom CA bundle; relaxing `cert_reqs` would make the
    encrypted connection trivially interceptable while still looking encrypted.
    """
    import ssl

    monkeypatch.setattr(
        queue_module.settings,
        "redis_url",
        "rediss://tailor-redis.abc123.cache.amazonaws.com:6379/0",
    )
    get_redis.cache_clear()
    try:
        pool = get_redis().connection_pool
        assert pool.connection_class is redis_lib.connection.SSLConnection

        connection = pool.connection_class(**pool.connection_kwargs)
        assert connection.cert_reqs == ssl.CERT_REQUIRED
        assert connection.check_hostname is True

        # A blocking pop that outlives its own socket read timeout raises on every empty poll.
        assert pool.connection_kwargs["socket_timeout"] > BLOCK_SECONDS
    finally:
        get_redis.cache_clear()
