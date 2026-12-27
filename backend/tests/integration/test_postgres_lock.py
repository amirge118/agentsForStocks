"""
The PostgreSQL advisory-lock path of PipelineLock, on a real PostgreSQL: two
engines stand for two processes (the worker and the API). Runs when
TEST_POSTGRES_URL is set. No migrations are needed; the lock is a session lock.
"""

import asyncio
import logging
import os
import time
from collections.abc import AsyncIterator, Callable

import pytest
from sqlalchemy import event, text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

from app.pipeline import lock as lock_module
from app.pipeline.lock import PipelineLock
from tests.ci_guard import POSTGRES_SKIP_REASON

POSTGRES_URL = os.environ.get("TEST_POSTGRES_URL")

pytestmark = [
    pytest.mark.integration,
    pytest.mark.skipif(not POSTGRES_URL, reason=POSTGRES_SKIP_REASON),
]

# Upper bound for waiting on the server or another task; never reached when it works
_BOUND_SECONDS = 10.0


@pytest.fixture
async def make_lock() -> AsyncIterator[Callable[..., PipelineLock]]:
    """PipelineLocks, each on its own engine (a separate pool, like a separate process)."""
    engines: list[AsyncEngine] = []

    def make(poll_seconds: float = 0.02) -> PipelineLock:
        assert POSTGRES_URL is not None
        engine = create_async_engine(POSTGRES_URL)
        engines.append(engine)
        factory = async_sessionmaker[AsyncSession](engine, expire_on_commit=False)
        return PipelineLock(factory, poll_seconds=poll_seconds)

    yield make
    for engine in engines:
        await engine.dispose()  # closes the pooled connections, dropping any lock left behind


async def test_second_engine_is_refused_while_the_first_holds_the_lock(make_lock) -> None:
    worker, api = make_lock(), make_lock()
    held = await worker.acquire()
    assert held is not None
    try:
        assert await api.acquire() is None
        assert await api.acquire(wait_seconds=0.05) is None
    finally:
        await held.release()
    again = await api.acquire()
    assert again is not None  # free again once the holder released it
    await again.release()


async def test_a_waiter_takes_the_lock_as_soon_as_the_holder_releases(
    make_lock, monkeypatch
) -> None:
    worker, api = make_lock(), make_lock()
    held = await worker.acquire()
    assert held is not None
    polled = asyncio.Event()
    real_sleep = asyncio.sleep

    async def sleep_and_signal(delay: float) -> None:
        polled.set()  # the waiter tried, was refused, and is about to wait
        await real_sleep(delay)

    monkeypatch.setattr(lock_module.asyncio, "sleep", sleep_and_signal)
    waiter = asyncio.create_task(api.acquire(wait_seconds=_BOUND_SECONDS))
    await asyncio.wait_for(polled.wait(), _BOUND_SECONDS)
    assert not waiter.done()  # still refused while the first run holds it
    await held.release()
    taken = await asyncio.wait_for(waiter, _BOUND_SECONDS)
    assert taken is not None
    await taken.release()


async def test_acquire_gives_up_after_wait_seconds(make_lock) -> None:
    worker, api = make_lock(), make_lock()
    held = await worker.acquire()
    assert held is not None
    try:
        started = time.monotonic()
        assert await api.acquire(wait_seconds=0.3) is None
        assert time.monotonic() - started >= 0.3  # it waited the whole time, not less
    finally:
        await held.release()


async def test_a_held_lock_is_released_when_its_connection_drops(make_lock) -> None:
    worker, api = make_lock(), make_lock()
    held = await worker.acquire()
    assert held is not None
    assert await api.acquire() is None
    # The process dies: the socket is cut without the unlock ever running
    conn = held._conn
    assert conn is not None
    raw = await conn.get_raw_connection()
    await raw.driver_connection.close()
    # The server notices the closed socket on its own time: wait for it, bounded
    taken = await api.acquire(wait_seconds=_BOUND_SECONDS)
    assert taken is not None
    await taken.release()


async def test_a_failing_unlock_is_logged_and_the_connection_is_still_closed(
    make_lock, caplog
) -> None:
    worker = make_lock()
    real = await worker._engine.connect()  # type: ignore[union-attr]

    class UnlockFails:
        """The real connection, except that executing the unlock raises."""

        async def execute(self, *args, **kwargs):
            raise RuntimeError("unlock exploded")

        async def invalidate(self) -> None:
            await real.invalidate()

        async def close(self) -> None:
            await real.close()

    held = lock_module.HeldLock(UnlockFails(), None)  # type: ignore[arg-type]
    with caplog.at_level(logging.WARNING, logger="app.pipeline.lock"):
        await held.release()  # must not raise
    assert "Could not release the pipeline lock" in caplog.text
    assert real.closed  # closed despite the failure
    await held.release()  # releasing twice is harmless


async def test_the_lock_is_free_after_an_unlock_that_failed(make_lock, caplog) -> None:
    worker, api = make_lock(), make_lock()
    held = await worker.acquire()
    assert held is not None and held._conn is not None
    # Abort the holder's transaction: the server then refuses the unlock, for real
    with pytest.raises(DBAPIError):
        await held._conn.execute(text("SELECT 1/0"))
    with caplog.at_level(logging.WARNING, logger="app.pipeline.lock"):
        await held.release()
    assert "Could not release the pipeline lock" in caplog.text
    # A connection that only went back to the pool would still hold the lock
    taken = await api.acquire(wait_seconds=_BOUND_SECONDS)
    assert taken is not None
    await taken.release()


async def test_the_lock_is_free_after_an_acquire_that_failed_once_it_was_taken(make_lock) -> None:
    worker, api = make_lock(), make_lock()
    assert worker._engine is not None

    def commit_fails(_conn) -> None:
        raise RuntimeError("commit exploded")

    # The server has granted the lock by the time the commit fails
    event.listen(worker._engine.sync_engine, "commit", commit_fails)
    with pytest.raises(RuntimeError, match="commit exploded"):
        await worker.acquire()
    taken = await api.acquire(wait_seconds=_BOUND_SECONDS)
    assert taken is not None
    await taken.release()


async def test_a_cancelled_wait_leaves_no_connection_behind(make_lock, monkeypatch) -> None:
    worker, api = make_lock(), make_lock()
    held = await worker.acquire()
    assert held is not None
    polled = asyncio.Event()
    real_sleep = asyncio.sleep

    async def sleep_and_signal(delay: float) -> None:
        polled.set()
        await real_sleep(delay)

    monkeypatch.setattr(lock_module.asyncio, "sleep", sleep_and_signal)
    waiter = asyncio.create_task(api.acquire(wait_seconds=_BOUND_SECONDS))
    await asyncio.wait_for(polled.wait(), _BOUND_SECONDS)
    waiter.cancel()
    with pytest.raises(asyncio.CancelledError):
        await waiter
    assert api._engine.pool.checkedout() == 0  # type: ignore[union-attr]
    await held.release()
    again = await api.acquire()
    assert again is not None  # the cancelled waiter did not take or strand the lock
    await again.release()
