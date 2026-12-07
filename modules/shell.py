"""Application shell: engine, global sidebar controls and the per-run context shared by every page."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import streamlit as st
from sqlalchemy import Engine

from database import queries as q
from database.connection import ensure_ready, refresh_demo_if_stale
from services import config, kpi_engine as k
from services.authentication import ROLE_NAMES, Actor


@dataclass
class Ctx:
    mode: str
    engine: Engine
    actor: Actor
    as_of: date
    period: str
    start: date
    end: date
    department: str | None
    settings: dict

    @property
    def is_demo(self) -> bool:
        return self.mode == "demo"


def _secret(name: str) -> str | None:
    try:
        return st.secrets.get(name)  # type: ignore[no-any-return]
    except Exception:  # no secrets.toml configured — fine for local demo
        return None


@st.cache_resource(show_spinner=False)
def engine_for(mode: str, url: str | None) -> Engine:
    return ensure_ready(mode, url)


def get_engine(mode: str) -> Engine:
    key = "DATABASE_URL_DEMO" if mode == "demo" else "DATABASE_URL_FACTUAL"
    url = _secret(key)
    engine = engine_for(mode, url)
    if refresh_demo_if_stale(engine, mode, url):
        flash(f"Demonstration data was regenerated for today ({config.today():%b %d}) so dates and deadlines stay "
              "realistic. Changes made to demo records on earlier days were reset.", "info")
    return engine


def ensure_daily_snapshot(engine: Engine, mode: str, as_of: date) -> None:
    """Write today's KPI snapshot once per session per day (cheap; keeps 'vs. yesterday' deltas available)."""
    from services import snapshots

    key = f"_snap_{mode}_{as_of}"
    if not st.session_state.get(key):
        snapshots.ensure_snapshots(engine, as_of)
        st.session_state[key] = True


def _init_state() -> None:
    st.session_state.setdefault("mode", config.DEFAULT_MODE if config.DEFAULT_MODE in config.MODES else "demo")
    st.session_state.setdefault("role", "Director of Operations")
    st.session_state.setdefault("period", "Last 30 days")
    st.session_state.setdefault("department", "All departments")
    st.session_state.setdefault("_flash", [])


def sidebar_controls() -> None:
    _init_state()
    sb = st.sidebar
    sb.markdown("##### Workspace")
    sb.radio("Data mode", list(config.MODES), format_func=lambda m: config.MODES[m], key="mode",
             help="Demonstration data exercises every workflow with synthetic records. "
                  "Case-study facts only shows nothing the case study did not state.")
    sb.selectbox("Simulated role", ROLE_NAMES, key="role",
                 help="Simulated role switching for the demonstration. This is NOT authentication — "
                      "production use requires company SSO.")
    sb.selectbox("Reporting period", config.REPORTING_PERIODS, key="period",
                 help="Applies to action-item completion, trends and period counts. Budget utilization is always "
                      "measured fiscal year to date.")
    sb.selectbox("Department", ["All departments"] + config.DEPARTMENTS, key="department",
                 help="Filters department-level tables and charts. The approved budget is set at group level.")


def build_context() -> Ctx:
    _init_state()
    mode = st.session_state["mode"]
    engine = get_engine(mode)
    actor = Actor(f"{st.session_state['role']} (simulated)", st.session_state["role"])
    as_of = config.today()
    ensure_daily_snapshot(engine, mode, as_of)
    with engine.connect() as conn:
        settings = q.get_settings(conn)
    start, end = k.reporting_period(st.session_state["period"], as_of, int(settings.get("fiscal_year_start_month", 1)))
    dept = st.session_state["department"]
    return Ctx(mode, engine, actor, as_of, st.session_state["period"], start, end,
               None if dept == "All departments" else dept, settings)


def context() -> Ctx:
    ctx = st.session_state.get("_ctx")
    if ctx is None:
        ctx = build_context()
        st.session_state["_ctx"] = ctx
    return ctx


def sidebar_footer(ctx: Ctx) -> None:
    with ctx.engine.connect() as conn:
        last = q.latest_update(conn)
    last_txt = f"{last:%b %d, %H:%M}" if last else "—"
    dialect = ctx.engine.dialect.name
    storage = " (local demo storage)" if dialect == "sqlite" else ""
    st.sidebar.markdown(
        f"<div class='ee-foot'>Business date <b>{ctx.as_of:%a %b %d, %Y}</b><br>"
        f"Last data change {last_txt}<br>Database: {dialect}{storage}<br><br>{config.DISCLAIMER}</div>",
        unsafe_allow_html=True)


def flash(message: str, kind: str = "success") -> None:
    st.session_state.setdefault("_flash", []).append((kind, message))


def show_flash() -> None:
    for kind, msg in st.session_state.get("_flash", []):
        {"success": st.success, "error": st.error, "warning": st.warning}.get(kind, st.info)(msg)
    st.session_state["_flash"] = []
