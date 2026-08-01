import logging
import time

from app.db import SessionLocal
from app.library.embedder import get_embedder
from app.pipeline.llm import get_client
from app.queue import (
    QUEUE_KEY,
    get_redis,
    process_one,
    recover_orphans,
    recover_pending,
)
from app.tracing import configure_tracing, flush_tracing, tracing_enabled

log = logging.getLogger("tailor.worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    configure_tracing()
    log.info("tracing %s", "enabled" if tracing_enabled() else "disabled")
    redis_client = get_redis()
    llm_client = get_client()
    embedder = get_embedder()

    recovered_pending = recover_pending(redis_client)
    if recovered_pending:
        log.warning("requeued %s work item(s) left in processing by a previous worker", recovered_pending)

    # Nothing can legitimately be mid-run before the poll loop starts, so anything in flight now was
    # stranded by a previous process that died without releasing it.
    with SessionLocal() as session:
        recovered = recover_orphans(session)
    if recovered:
        log.warning("released %s run(s) left in flight by a previous worker", recovered)

    log.info("worker ready, polling %s", QUEUE_KEY)

    while True:
        try:
            with SessionLocal() as session:
                worked = process_one(session, redis_client, llm_client, embedder)
            if not worked:
                continue
            flush_tracing()
        except Exception:
            log.exception("run failed")
            flush_tracing()
            time.sleep(1)


if __name__ == "__main__":
    main()
