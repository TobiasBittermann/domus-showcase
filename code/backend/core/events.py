"""Tells open browsers when data of their household changed (Server-Sent Events).

In-process: works with the single backend process Domus runs with. Several
processes would need a shared channel instead (e.g. PostgreSQL LISTEN/NOTIFY).
"""

import asyncio
import uuid
from collections import defaultdict
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

# Put into a queue when the server shuts down: open streams end
_CLOSE = "__close__"


class EventBroker:
    def __init__(self) -> None:
        self._subscribers: dict[uuid.UUID, set[asyncio.Queue[str]]] = defaultdict(set)
        self._loop: asyncio.AbstractEventLoop | None = None

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop

    def stop(self) -> None:
        """Ends all open streams, so the server can shut down right away."""
        for queues in self._subscribers.values():
            for queue in queues:
                queue.put_nowait(_CLOSE)
        self._loop = None

    @asynccontextmanager
    async def subscribe(self, household_id: uuid.UUID) -> AsyncIterator[asyncio.Queue[str]]:
        queue: asyncio.Queue[str] = asyncio.Queue(maxsize=100)
        self._subscribers[household_id].add(queue)
        try:
            yield queue
        finally:
            self._subscribers[household_id].discard(queue)
            if not self._subscribers[household_id]:
                del self._subscribers[household_id]

    def publish(self, household_id: uuid.UUID, topic: str) -> None:
        """Callable from any thread (the API routes run in a thread pool)."""
        if self._loop is not None and household_id in self._subscribers:
            self._loop.call_soon_threadsafe(self._deliver, household_id, topic)

    def _deliver(self, household_id: uuid.UUID, topic: str) -> None:
        for queue in self._subscribers.get(household_id, ()):
            # A browser that does not read for a while misses nothing important:
            # one pending "changed" is enough to reload
            if not queue.full():
                queue.put_nowait(topic)


broker = EventBroker()
CLOSE = _CLOSE
