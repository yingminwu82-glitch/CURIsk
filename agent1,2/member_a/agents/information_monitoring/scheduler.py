from __future__ import annotations

import logging
import time

from apscheduler.schedulers.background import BackgroundScheduler

from .factory import build_default_service
from .service import MonitoringService

logger = logging.getLogger(__name__)


def build_scheduler(service: MonitoringService) -> BackgroundScheduler:
    scheduler = BackgroundScheduler(timezone="UTC")
    for source in service.list_sources(enabled_only=True):
        scheduler.add_job(
            service.run_once,
            trigger="interval",
            seconds=max(1, source.schedule_seconds),
            id=f"agent1:{source.source_id}",
            name=f"Monitor {source.source_id}",
            kwargs={"source_ids": [source.source_id]},
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )
    return scheduler


def main() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
    )
    service = build_default_service()
    scheduler = build_scheduler(service)
    scheduler.start()
    logger.info("Agent 1 scheduler started with %d jobs", len(scheduler.get_jobs()))
    try:
        while True:
            time.sleep(3600)
    except (KeyboardInterrupt, SystemExit):
        logger.info("Agent 1 scheduler stopping")
        scheduler.shutdown(wait=False)
        service.close()


if __name__ == "__main__":
    main()
