"""Engine creation and database bootstrap."""
from __future__ import annotations

import threading

from sqlalchemy import Engine, create_engine, event, func, select

from database.models import metadata, roles
from services import config

_ENGINES: dict[str, Engine] = {}
_LOCK = threading.Lock()


def _make_engine(url: str) -> Engine:
    if url.startswith("sqlite"):
        engine = create_engine(url, future=True, connect_args={"check_same_thread": False, "timeout": 15})

        @event.listens_for(engine, "connect")
        def _sqlite_pragmas(dbapi_conn, _record):  # pragma: no cover - driver hook
            cur = dbapi_conn.cursor()
            cur.execute("PRAGMA foreign_keys=ON")
            cur.execute("PRAGMA journal_mode=WAL")
            cur.close()

        return engine
    return create_engine(url, future=True, pool_pre_ping=True)


def get_engine(mode: str, url: str | None = None) -> Engine:
    """Return a cached engine for a data mode (or an explicit URL, used by tests)."""
    key = url or mode
    with _LOCK:
        if key not in _ENGINES:
            _ENGINES[key] = _make_engine(url or config.database_url(mode))
        return _ENGINES[key]


def dispose_all() -> None:
    with _LOCK:
        for engine in _ENGINES.values():
            engine.dispose()
        _ENGINES.clear()


def init_db(engine: Engine) -> None:
    metadata.create_all(engine)


def is_seeded(engine: Engine) -> bool:
    with engine.connect() as conn:
        return (conn.execute(select(func.count()).select_from(roles)).scalar() or 0) > 0


def ensure_ready(mode: str, url: str | None = None) -> Engine:
    """Create tables and load seed data for the mode if the database is empty."""
    from database.seed_demo_data import seed

    engine = get_engine(mode, url)
    init_db(engine)
    if not is_seeded(engine):
        seed(engine, mode)
    return engine


def reset_database(mode: str, url: str | None = None) -> Engine:
    """Drop and recreate all tables, then re-seed. Used for the demo reset button and tests."""
    from database.seed_demo_data import seed

    engine = get_engine(mode, url)
    metadata.drop_all(engine)
    metadata.create_all(engine)
    seed(engine, mode)
    return engine
