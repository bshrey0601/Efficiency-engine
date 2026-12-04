"""Module 10 — Data Sources & Audit Trail."""
from __future__ import annotations

import pandas as pd
import streamlit as st

from database import queries as q
from modules import ui
from modules.shell import context
from services import config, kpi_engine as k
from services.source_tracking import provenance


def render() -> None:
    ctx = context()
    ui.page_header("Data Sources & Audit Trail",
                   "Every fact, record and KPI has a traceable origin: case-study fact, internal record, official "
                   "external source, or simulated data.", ctx)
    if not ui.guard(ctx, "audit"):
        return
    a = ctx.actor
    with ctx.engine.connect() as conn:
        src = q.sources(conn)
        audit = q.audit_log(conn, a, 1000)
        imports = q.import_log(conn)
        kpis = k.primary_kpis(conn, a, ctx.as_of, ctx.start, ctx.end, ctx.settings)

    cat_counts = src.category.map(config.SOURCE_CATEGORIES).value_counts()
    ui.chips([(int(cat_counts.get(lbl, 0)), lbl, "neutral") for lbl in config.SOURCE_CATEGORIES.values()])
    tabs = st.tabs(["Source registry", "KPI lineage", "Audit log", "Record provenance", "Import history"])
    with tabs[0]:
        cats = st.multiselect("Category", list(config.SOURCE_CATEGORIES.values()), key="src_cat")
        v = src.assign(category=src.category.map(config.SOURCE_CATEGORIES))
        if cats:
            v = v[v.category.isin(cats)]
        st.dataframe(v, hide_index=True, key="src_tbl", height=420,
                     column_config={"reference": st.column_config.TextColumn("URL / internal reference"),
                                    "access_date": st.column_config.DateColumn("access date"),
                                    "last_updated": st.column_config.DatetimeColumn("last updated", format="MMM D, YYYY")})
        st.caption("External references were opened and checked on the access date shown. Public websites are never "
                   "cited as evidence for private budgets, candidates or internal performance.")
        ui.download_df(v, "source_registry.csv", key="src_dl")
    with tabs[1]:
        for kpi in kpis:
            with st.container(border=True):
                st.markdown(f"**{kpi.name}: {kpi.display}** — {kpi.headline}")
                st.caption(kpi.formula)
                ui.lineage(kpi, f"aud_{kpi.key}")
    with tabs[2]:
        f = st.columns(3)
        acts = f[0].multiselect("Action", sorted(audit.action.unique()) if not audit.empty else [], key="aud_act")
        ents = f[1].multiselect("Entity", sorted(audit.entity_type.dropna().unique()) if not audit.empty else [], key="aud_ent")
        who = f[2].text_input("Actor contains", key="aud_who")
        v = audit
        if acts:
            v = v[v.action.isin(acts)]
        if ents:
            v = v[v.entity_type.isin(ents)]
        if who:
            v = v[v.actor.fillna("").str.contains(who, case=False)]
        st.dataframe(v, hide_index=True, key="aud_tbl", height=420,
                     column_config={"logged_at": st.column_config.DatetimeColumn("time", format="MMM D HH:mm:ss")})
        ui.download_df(v, "audit_log.csv", key="aud_dl")
    with tabs[3]:
        c1, c2 = st.columns([1, 2])
        et = c1.selectbox("Record type", ["financial_transaction", "requisition", "action_item", "administrative_request",
                                          "candidate", "candidate_application", "decision", "setting"], key="prov_type")
        eid = c2.text_input("Record ID", key="prov_id", placeholder="e.g. TXN-DEMO-DUP, REQ-101, AI-030, ADM-…")
        if eid:
            with ctx.engine.connect() as conn:
                hist, s = provenance(conn, a, et, eid.strip())
            if not s.empty:
                st.markdown("**Registered source**")
                st.dataframe(s, hide_index=True, key="prov_src")
            st.markdown("**Change history**")
            if hist.empty:
                ui.empty("No audit entries for this record (seeded records are logged at database level).")
            else:
                st.dataframe(hist, hide_index=True, key="prov_hist")
    with tabs[4]:
        if imports.empty:
            ui.empty("No imports yet.")
        else:
            st.dataframe(imports, hide_index=True, key="aud_imp")
