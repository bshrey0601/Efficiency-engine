"""Module 11 — Settings & Administration."""
from __future__ import annotations

from pathlib import Path

import pandas as pd
import streamlit as st

from database import queries as q
from database.connection import reset_database
from modules import ui
from modules.shell import context, engine_for, flash
from services import config
from services.authentication import ROLE_SCOPES, SCOPES


def render() -> None:
    ctx = context()
    ui.page_header("Settings & Administration", "Thresholds, routing, data management and access model.", ctx)
    if not ui.guard(ctx, "settings"):
        return
    a = ctx.actor
    tabs = st.tabs(["Thresholds", "Request routing", "Data management", "Access model", "Environment & security"])
    with ctx.engine.connect() as conn:
        tbl = q.settings_table(conn)

    with tabs[0]:
        st.caption("All thresholds are demonstration assumptions (source ASM-01), not company policy. Changes take effect "
                   "immediately in KPIs, exceptions and automation rules, and are written to the audit log.")
        th = tbl[~tbl.key.str.startswith(("routing.", "system."))]
        with st.form("set_thresholds"):
            new = {}
            cols = st.columns(2)
            for i, r in enumerate(th.itertuples()):
                col = cols[i % 2]
                if r.value_type == "int":
                    new[r.key] = col.number_input(r.key, value=int(float(r.value)), step=1, help=r.description, key=f"set_{r.key}")
                elif r.value_type == "float":
                    new[r.key] = col.number_input(r.key, value=float(r.value), help=r.description, key=f"set_{r.key}")
                else:
                    new[r.key] = col.text_input(r.key, value=r.value, help=r.description, key=f"set_{r.key}")
            if st.form_submit_button("Save thresholds", type="primary"):
                bad = [k_ for k_, v in new.items() if isinstance(v, (int, float)) and v < 0]
                if "fiscal_year_start_month" in new and not 1 <= int(new["fiscal_year_start_month"]) <= 12:
                    bad.append("fiscal_year_start_month")
                if bad:
                    st.error(f"Invalid values: {', '.join(bad)}")
                else:
                    changed = 0
                    with ctx.engine.begin() as conn:
                        for k_, v in new.items():
                            old = th.set_index("key").loc[k_, "value"]
                            if str(v) != str(old) and not (isinstance(v, float) and float(old) == v):
                                q.set_setting(conn, a, k_, v)
                                changed += 1
                    flash(f"{changed} threshold(s) updated.")
                    st.rerun()
    with tabs[1]:
        rt = tbl[tbl.key.str.startswith("routing.")]
        with st.form("set_routing"):
            vals = {r.key: st.text_input(r.key.replace("routing.", "Owner for "), value=r.value, key=f"rt_{r.key}") for r in rt.itertuples()}
            if st.form_submit_button("Save routing", type="primary"):
                with ctx.engine.begin() as conn:
                    for k_, v in vals.items():
                        if v.strip() and v != rt.set_index("key").loc[k_, "value"]:
                            q.set_setting(conn, a, k_, v.strip())
                flash("Routing saved. New requests use the updated owners.")
                st.rerun()
    with tabs[2]:
        st.markdown(f"**Current data mode:** {config.MODES[ctx.mode]}")
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Reset this mode's database**")
            st.caption("Drops all tables and reloads the seed data for the current mode. Use before a demo.")
            confirm = st.text_input("Type RESET to confirm", key="set_reset_confirm")
            if st.button("Reset database", disabled=confirm != "RESET", key="set_reset", icon=":material/restart_alt:"):
                reset_database(ctx.mode, None if ctx.engine.dialect.name == "sqlite" else ctx.engine.url.render_as_string(hide_password=False))
                engine_for.clear()
                flash(f"{config.MODES[ctx.mode]} database reset and re-seeded.")
                st.rerun()
        with c2:
            st.markdown("**Backup**")
            if ctx.engine.dialect.name == "sqlite":
                path = Path(ctx.engine.url.database)
                if path.exists():
                    with ctx.engine.connect() as conn:
                        conn.exec_driver_sql("PRAGMA wal_checkpoint(FULL)")
                    st.download_button("Download SQLite backup", path.read_bytes(), f"efficiency_engine_{ctx.mode}_{ctx.as_of}.db",
                                       mime="application/octet-stream", key="set_backup", icon=":material/backup:")
                st.caption("For production, use the managed database's backups (e.g. PostgreSQL SQL dumps or continuous "
                           "archiving — EXT-07) and test restores.")
            else:
                st.caption("Backups are handled by the managed PostgreSQL service (see docs/security_and_privacy.md).")
    with tabs[3]:
        st.html("<div class='ee-banner ee-banner--denied'><b>Simulated roles.</b> The sidebar role selector demonstrates "
                "role-based access. It is not authentication. Production requires company SSO mapped to these roles.</div>")
        matrix = pd.DataFrame([{**{"role": r}, **{s: ("✓" if s in sc else "") for s in SCOPES}} for r, sc in ROLE_SCOPES.items()])
        st.dataframe(matrix, hide_index=True, key="set_matrix")
        st.caption("Checks run in the page (what you can open) and again in the data-access layer (what a query may return).")
    with tabs[4]:
        env = {
            "Database dialect": ctx.engine.dialect.name,
            "Database location": "local SQLite file (demo only)" if ctx.engine.dialect.name == "sqlite" else "external database (URL hidden)",
            "Data mode": config.MODES[ctx.mode],
            "Business date": str(ctx.as_of) + (" (pinned by EE_AS_OF)" if __import__("os").getenv("EE_AS_OF") else ""),
            "External notification delivery": "Not configured",
            "Authentication": "Simulated roles (no SSO configured)",
        }
        st.table(pd.DataFrame(list(env.items()), columns=["setting", "value"]))
        st.markdown("""
- **Secrets** live in `.streamlit/secrets.toml` or environment variables — never in the repository.
- **Demo vs. production separation:** demonstration and case-study data use separate databases; production should use a separate, approved database and deployment.
- **Exports** (CSV, Excel, PDF, backups) are limited to roles with the relevant scope and are logged where they change data.
- **Recruitment privacy:** anonymized candidate IDs; no ranking, scoring or inferred attributes.
- See `docs/security_and_privacy.md` for retention, backups and the production checklist.
""")
