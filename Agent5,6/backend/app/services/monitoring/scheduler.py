"""Optional in-process periodic monitoring scheduler (started/stopped via API)."""
from __future__ import annotations

import threading
from datetime import datetime, timezone

from app.shared.core.database import SessionLocal
from app.models.monitoring_entities import MonitorTarget
from app.services.monitoring.pipeline import run_monitoring


class MonitorScheduler:
    def __init__(self) -> None:
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self.interval_seconds = 120
        self.running = False
        self.last_tick: str | None = None
        self.last_error: str | None = None

    def start(self, interval_seconds: int = 120) -> dict:
        self.stop()
        self.interval_seconds = max(10, int(interval_seconds))
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._loop, args=(self._stop,), daemon=True)
        self.running = True
        self._thread.start()
        return self.info()

    def stop(self) -> dict:
        self._stop.set()
        self._thread = None
        self.running = False
        return self.info()

    def _loop(self, stop_event: threading.Event) -> None:
        while not stop_event.is_set():
            try:
                self.tick()
            except Exception as exc:  # never crash the scheduler
                self.last_error = str(exc)[:300]
            stop_event.wait(self.interval_seconds)

    def tick(self) -> None:
        self.last_tick = datetime.now(timezone.utc).isoformat()
        db = SessionLocal()
        try:
            for target in db.query(MonitorTarget).all():
                try:
                    run_monitoring(db, target)
                except Exception as exc:
                    db.rollback()
                    self.last_error = str(exc)[:300]
        finally:
            db.close()

    def info(self) -> dict:
        return {"running": self.running, "interval_seconds": self.interval_seconds, "last_tick": self.last_tick, "last_error": self.last_error}


scheduler = MonitorScheduler()
