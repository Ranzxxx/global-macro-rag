"""Process-wide PostgreSQL connection pool for read-only research services."""

from __future__ import annotations

from threading import Lock

from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from backend.app.services.report_search import DatabaseSettings


_pool: ConnectionPool | None = None
_pool_lock = Lock()


def build_connection_pool(settings: DatabaseSettings) -> ConnectionPool:
    """Create, but do not eagerly validate, a pool for one application process."""

    if settings.postgres_pool_min_size > settings.postgres_pool_max_size:
        raise ValueError("POSTGRES_POOL_MIN_SIZE 不能大于 POSTGRES_POOL_MAX_SIZE。")

    return ConnectionPool(
        conninfo="",
        kwargs={
            "host": settings.postgres_host,
            "port": settings.postgres_port,
            "dbname": settings.postgres_db,
            "user": settings.postgres_user,
            "password": settings.postgres_password.get_secret_value(),
            "connect_timeout": 3,
            "row_factory": dict_row,
        },
        min_size=settings.postgres_pool_min_size,
        max_size=settings.postgres_pool_max_size,
        open=False,
    )


def get_database_connection_pool(settings: DatabaseSettings) -> ConnectionPool:
    """Return the shared pool, opening it without making startup depend on PostgreSQL."""

    global _pool
    with _pool_lock:
        if _pool is None:
            _pool = build_connection_pool(settings)
            _pool.open(wait=False)
        return _pool


def close_database_connection_pool() -> None:
    """Release all pool connections during FastAPI shutdown or test cleanup."""

    global _pool
    with _pool_lock:
        if _pool is not None:
            _pool.close()
            _pool = None
