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
    """Create tables and load seed data for the mode if the database is empty.

    Existing databases are upgraded in place: new tables are created and missing
    reference rows (automation rules, settings) are added. Records are never changed.
    """
    from database.seed_demo_data import seed

    engine = get_engine(mode, url)
    init_db(engine)
    if not is_seeded(engine):
        seed(engine, mode)
    else:
        upgrade_reference(engine)
    return engine


def upgrade_reference(engine: Engine) -> None:
    """Insert reference rows added in later versions (idempotent)."""
    from sqlalchemy import insert

    from database import models as m
    from database.seed_demo_data import AUTOMATION_RULES

    with engine.begin() as conn:
        have = set(conn.execute(select(m.automation_rules.c.rule_id)).scalars())
        missing = [r for r in AUTOMATION_RULES if r[0] not in have]
        if missing:
            conn.execute(insert(m.automation_rules), [
                dict(rule_id=r, name=n, module=mod, purpose=p, trigger_condition=t, frequency=f, enabled=True)
                for r, n, mod, p, t, f in missing])
        keys = set(conn.execute(select(m.application_settings.c.key)).scalars())
        add = [dict(key=k, value=str(v), value_type=t, description=d, is_assumption=True, updated_by="upgrade")
               for k, (v, t, d) in config.DEFAULT_SETTINGS.items() if k not in keys]
        if add:
            conn.execute(insert(m.application_settings), add)


_REFRESH_LOCK = threading.Lock()


def demo_seed_date(engine: Engine):
    from database import models as m

    with engine.connect() as conn:
        return conn.execute(select(m.application_settings.c.value)
                            .where(m.application_settings.c.key == "system.seed_date")).scalar()


def refresh_demo_if_stale(engine: Engine, mode: str, url: str | None = None) -> bool:
    """Keep demonstration data realistic: if the synthetic records were generated for an
    earlier business date, regenerate them for today. Demo mode only; never touches
    the case-study-facts database. Disable with EE_DEMO_ROLLING=false.

    Returns True when the demo data was regenerated.
    """
    import os

    if mode != "demo" or os.getenv("EE_DEMO_ROLLING", "true").lower() == "false":
        return False
    today = config.today().isoformat()
    if demo_seed_date(engine) == today:
        return False
    with _REFRESH_LOCK:
        if demo_seed_date(engine) == today:  # another session refreshed it meanwhile
            return False
        reset_database(mode, url)
    return True


def reset_database(mode: str, url: str | None = None) -> Engine:
    """Drop and recreate all tables, then re-seed. Used for the demo reset button and tests."""
    from database.seed_demo_data import seed

    engine = get_engine(mode, url)
    metadata.drop_all(engine)
    metadata.create_all(engine)
    seed(engine, mode)
    return engine
