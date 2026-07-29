import logging
import time

from app.db import SessionLocal
from app.pipeline.llm import get_client
from app.queue import QUEUE_KEY, get_redis, process_one

log = logging.getLogger("tailor.worker")


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")
    redis_client = get_redis()
    llm_client = get_client()
    log.info("worker ready, polling %s", QUEUE_KEY)

    while True:
        try:
            with SessionLocal() as session:
                worked = process_one(session, redis_client, llm_client)
            if not worked:
                continue
        except Exception:
            log.exception("run failed")
            time.sleep(1)


if __name__ == "__main__":
    main()
