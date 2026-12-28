"""Lightweight Background Clock Worker for EUNICE Scheduler."""
import asyncio
from typing import Optional

from eunice.foundation.utils.logger import logger
from .contracts import ISchedulerService


class SchedulerWorker:
    """Polls due scheduled jobs asynchronously at a fixed .env interval."""

    def __init__(self, scheduler: ISchedulerService, poll_interval_seconds: int = 5):
        self._scheduler = scheduler
        self._poll_seconds = max(1, int(poll_interval_seconds))
        self._task: Optional[asyncio.Task] = None
        self._stop_event = asyncio.Event()

    async def _loop(self) -> None:
        logger.info(f"Scheduler Worker started (poll={self._poll_seconds}s).")
        while not self._stop_event.is_set():
            try:
                await self._scheduler.run_due_jobs()
            except asyncio.CancelledError:
                break
            except Exception as exc:
                logger.warning(f"Scheduler tick warning: {exc}")

            try:
                await asyncio.wait_for(self._stop_event.wait(), timeout=float(self._poll_seconds))
            except asyncio.TimeoutError:
                continue
            except asyncio.CancelledError:
                break

    def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._stop_event.clear()
        self._task = asyncio.create_task(self._loop(), name="eunice-scheduler-worker")

    async def stop(self) -> None:
        self._stop_event.set()
        if self._task is not None and not self._task.done():
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
