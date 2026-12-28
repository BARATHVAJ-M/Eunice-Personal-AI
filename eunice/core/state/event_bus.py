"""Central internal asynchronous event bus."""
import asyncio
from typing import Any, Callable, Dict, List, Set
from eunice.core.schemas.events import CoreEvent, EventType
from eunice.foundation.utils.logger import logger


class InternalEventBus:
    """Asynchronous pub/sub event bus with task tracking and error logging."""

    def __init__(self):
        self._subscribers: Dict[EventType, List[Callable[[CoreEvent], Any]]] = {}
        self._bg_tasks: Set[asyncio.Task] = set()

    def subscribe(self, event_type: EventType, handler: Callable[[CoreEvent], Any]) -> None:
        handlers = self._subscribers.setdefault(event_type, [])
        if handler not in handlers:
            handlers.append(handler)

    def unsubscribe(self, event_type: EventType, handler: Callable[[CoreEvent], Any]) -> None:
        handlers = self._subscribers.get(event_type)
        if handlers and handler in handlers:
            handlers.remove(handler)

    def clear(self) -> None:
        self._subscribers.clear()

    async def shutdown(self) -> None:
        """Cancels and awaits any in-flight async subscriber tasks before clearing subscribers."""
        pending = [t for t in self._bg_tasks if not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        self._bg_tasks.clear()
        self._subscribers.clear()

    def _on_task_done(self, task: asyncio.Task) -> None:
        self._bg_tasks.discard(task)
        if task.cancelled():
            return
        exc = task.exception()
        if exc is not None:
            logger.warning(f"InternalEventBus subscriber failed: {exc}")

    async def publish(self, event: CoreEvent) -> None:
        handlers = list(self._subscribers.get(event.event_type, []))
        for h in handlers:
            if asyncio.iscoroutinefunction(h):
                bg = asyncio.create_task(h(event))
                self._bg_tasks.add(bg)
                bg.add_done_callback(self._on_task_done)
            else:
                try:
                    h(event)
                except Exception as exc:
                    logger.warning(f"InternalEventBus sync subscriber failed: {exc}")
