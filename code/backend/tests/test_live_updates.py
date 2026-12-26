"""Live updates of the shopping list (Server-Sent Events)."""

import asyncio
import threading
import uuid

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.events import CLOSE, EventBroker
from app.household.household_models import Household
from tests.flows import invite_token, register


def test_broker_delivers_to_the_household_only():
    async def scenario() -> tuple[str, bool]:
        broker = EventBroker()
        broker.start(asyncio.get_running_loop())
        mine, other = uuid.uuid4(), uuid.uuid4()
        async with broker.subscribe(mine) as q1, broker.subscribe(other) as q2:
            # Published from another thread, like the API routes do
            await asyncio.to_thread(broker.publish, mine, "shopping")
            got = await asyncio.wait_for(q1.get(), 1)
            await asyncio.sleep(0.01)
            other_empty = q2.empty()
            broker.stop()
            assert await q1.get() == CLOSE
        return got, other_empty

    assert asyncio.run(scenario()) == ("shopping", True)


def test_publishing_without_listeners_or_loop_is_harmless():
    broker = EventBroker()
    broker.publish(uuid.uuid4(), "shopping")


@pytest.fixture
def member(client: TestClient, db: Session, household: Household) -> None:
    register(client, invite_token(db, household))


def test_stream_needs_login(client):
    assert client.get("/api/shopping/events").status_code == 401


def test_stream_reports_changes(client, member, monkeypatch):
    monkeypatch.setattr(get_settings(), "sse_ping_seconds", 0.2)
    lines: list[str] = []
    connected = threading.Event()

    def read() -> None:
        with client.stream("GET", "/api/shopping/events") as r:
            assert r.headers["content-type"].startswith("text/event-stream")
            for line in r.iter_lines():
                lines.append(line)
                if line == "retry: 5000":
                    connected.set()
                if line == "data: changed":
                    return

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    assert connected.wait(5)
    # Give the stream a moment to subscribe, then change the list
    threading.Event().wait(0.3)
    assert client.post("/api/shopping", json={"name": "Milch"}).status_code == 201
    reader.join(5)
    assert not reader.is_alive()
    assert "event: shopping" in lines
    assert "event: ping" in lines
