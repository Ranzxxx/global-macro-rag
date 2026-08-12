"""Unit tests for shared database-pool lifecycle without PostgreSQL."""

import asyncio
from contextlib import contextmanager

import pytest

from backend.app import main
from backend.app.services import database_pool
from backend.app.services.report_search import DatabaseSettings, ReportSearchService


class FakeConnectionPool:
    """Records lifecycle calls while avoiding a real network connection."""

    def __init__(self, *args, **kwargs) -> None:
        self.args = args
        self.kwargs = kwargs
        self.open_calls: list[bool] = []
        self.close_calls = 0
        self.connection_calls = 0

    def open(self, *, wait: bool) -> None:
        self.open_calls.append(wait)

    def close(self) -> None:
        self.close_calls += 1

    @contextmanager
    def connection(self):
        self.connection_calls += 1
        yield object()


def _settings() -> DatabaseSettings:
    return DatabaseSettings(
        postgres_db="test_db",
        postgres_user="test_user",
        postgres_password="test_password",
        postgres_host="127.0.0.1",
        postgres_port=5432,
    )


@pytest.fixture(autouse=True)
def reset_shared_pool() -> None:
    database_pool.close_database_connection_pool()
    yield
    database_pool.close_database_connection_pool()


def test_shared_pool_is_opened_lazily_and_closed(monkeypatch) -> None:
    monkeypatch.setattr(database_pool, "ConnectionPool", FakeConnectionPool)

    pool = database_pool.get_database_connection_pool(_settings())

    assert isinstance(pool, FakeConnectionPool)
    assert pool.open_calls == [False]
    assert pool.kwargs["min_size"] == 1
    assert pool.kwargs["max_size"] == 4
    assert pool.kwargs["kwargs"]["connect_timeout"] == 3

    database_pool.close_database_connection_pool()

    assert pool.close_calls == 1


def test_report_search_uses_an_injected_pool() -> None:
    pool = FakeConnectionPool()
    service = ReportSearchService(_settings(), connection_pool=pool)

    with service._connect():
        pass

    assert pool.connection_calls == 1


def test_fastapi_lifespan_creates_and_closes_the_shared_pool(monkeypatch) -> None:
    calls: list[str] = []

    def open_pool(_: DatabaseSettings) -> FakeConnectionPool:
        calls.append("open")
        return FakeConnectionPool()

    def close_pool() -> None:
        calls.append("close")

    monkeypatch.setattr(main, "get_database_connection_pool", open_pool)
    monkeypatch.setattr(main, "close_database_connection_pool", close_pool)

    async def exercise_lifespan() -> None:
        async with main.lifespan(main.app):
            assert calls == ["open"]

    asyncio.run(exercise_lifespan())
    assert calls == ["open", "close"]
