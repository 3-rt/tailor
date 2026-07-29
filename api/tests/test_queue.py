import pytest

from app.models import Job
from app.pipeline.state import JobState
from app.queue import QUEUE_KEY, claim, dequeue, enqueue, process_one


class FakeRedis:
    """Minimal list-backed stand-in for the two redis commands the queue uses."""

    def __init__(self):
        self.lists: dict[str, list[str]] = {}

    def lpush(self, key, value):
        self.lists.setdefault(key, []).insert(0, value)

    def brpop(self, key, timeout=0):
        items = self.lists.get(key) or []
        if not items:
            return None
        return (key, items.pop())


def _job(session, status="saved") -> Job:
    job = Job(status=status, source_kind="text", source_value="raw jd")
    session.add(job)
    session.flush()
    return job


def test_enqueue_then_dequeue_round_trips():
    redis = FakeRedis()
    enqueue(redis, "job-1")
    enqueue(redis, "job-2")

    assert dequeue(redis) == "job-1", "the queue must be FIFO"
    assert dequeue(redis) == "job-2"
    assert dequeue(redis) is None


def test_enqueue_writes_to_the_shared_key():
    redis = FakeRedis()
    enqueue(redis, "job-1")
    assert redis.lists[QUEUE_KEY] == ["job-1"]


def test_claim_moves_the_job_out_of_a_runnable_status(session):
    job = _job(session)
    claimed = claim(session, str(job.id))
    session.commit()

    assert claimed is not None
    assert claimed.status == "running"


def test_claim_returns_none_for_an_already_running_job(session):
    """A duplicate queue entry must not start a second run of the same job."""
    job = _job(session, status="running")
    assert claim(session, str(job.id)) is None


def test_claim_allows_retrying_a_failed_job(session):
    job = _job(session, status="failed")
    assert claim(session, str(job.id)) is not None


def test_claim_returns_none_for_an_unknown_job(session):
    assert claim(session, "11111111-1111-1111-1111-111111111111") is None


def test_process_one_runs_the_pipeline_for_a_queued_job(session, monkeypatch):
    ran = []

    def fake_run(sess, job, llm_client):
        ran.append(job.id)
        return JobState(job_id=str(job.id), source_kind=job.source_kind, source_value=job.source_value)

    monkeypatch.setattr("app.queue.run_pipeline", fake_run)
    job = _job(session)
    redis = FakeRedis()
    enqueue(redis, str(job.id))

    assert process_one(session, redis, llm_client=object()) is True
    assert ran == [job.id]


def test_process_one_returns_false_on_an_empty_queue(session):
    assert process_one(session, FakeRedis(), llm_client=object()) is False


def test_process_one_marks_the_job_failed_when_the_pipeline_raises(session, monkeypatch):
    def boom(sess, job, llm_client):
        raise RuntimeError("worker blew up")

    monkeypatch.setattr("app.queue.run_pipeline", boom)
    job = _job(session)
    redis = FakeRedis()
    enqueue(redis, str(job.id))

    with pytest.raises(RuntimeError):
        process_one(session, redis, llm_client=object())

    session.rollback()
    session.expire_all()
    assert session.get(Job, job.id).status == "failed", "a crashed run must not leave the job stuck in running"
