"""Module 6 — Unified Data Intake Center."""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from database import queries as q
from modules import ui
from modules.shell import context, flash
from services import config, intake
from services.authentication import ENTITY_WRITE_SCOPE, can
from services.validation import ENTITY_LABELS, SPECS, apply_mapping, auto_map_columns, read_upload, sample, template

ENTERPRISE_FEEDS = """
| Future source (authorized) | How it would feed this architecture |
|---|---|
| Shared mailbox (budget emails) | Power Automate flow parses approved invoice emails into the financial-record template → same validation → database |
| SharePoint / Microsoft Lists | Lists become the system of record for intake forms; Microsoft Graph `list` items are synced on a schedule |
| HR / applicant tracking system | Requisition and candidate-stage export (CSV/API) mapped to the recruitment templates |
| Finance / ERP system | Approved actuals and purchase orders imported as Actual and Commitment records — no double counting |
| Microsoft Teams | Meeting notes / Planner tasks mapped to action items; reminders posted via a Teams Workflow webhook |
"""


def _xlsx(df: pd.DataFrame) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        df.to_excel(xw, sheet_name="data", index=False)
    return buf.getvalue()


def render() -> None:
    ctx = context()
    ui.page_header("Unified Data Intake Center",
                   "One front door for operational data: templates → upload → map → validate → preview → approve → commit.", ctx)
    if not ui.guard(ctx, "intake"):
        return
    a = ctx.actor
    allowed = [e for e in SPECS if can(a, ENTITY_WRITE_SCOPE[e])]
    if not allowed:
        st.info("Your simulated role cannot import any dataset.")
        return
    entity = st.selectbox("Dataset", allowed, format_func=ENTITY_LABELS.get, key="in_entity")
    spec = SPECS[entity]

    c1, c2, c3 = st.columns(3)
    c1.download_button("Blank template (CSV)", template(entity).to_csv(index=False).encode(), f"template_{entity}.csv",
                       mime="text/csv", key="in_tpl_csv", icon=":material/description:")
    c2.download_button("Blank template (Excel)", _xlsx(template(entity)), f"template_{entity}.xlsx", key="in_tpl_x",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", icon=":material/table_view:")
    c3.download_button("Example row (CSV)", sample(entity).to_csv(index=False).encode(), f"example_{entity}.csv",
                       mime="text/csv", key="in_sample", icon=":material/lightbulb:")
    with st.expander("Field rules for this dataset"):
        st.dataframe(pd.DataFrame([dict(field=f, type=v["type"], required=bool(v.get("required")),
                                        allowed=", ".join(v.get("allowed", [])), also_accepts=", ".join(v.get("aliases", [])))
                                   for f, v in spec.items()]), hide_index=True, key="in_rules")

    mode_tab, manual_tab, hist_tab, future_tab = st.tabs(["Upload file", "Manual entry grid", "Import history", "Enterprise feeds"])
    with mode_tab:
        up = st.file_uploader("Upload CSV or Excel", type=["csv", "xlsx"], key=f"in_up_{entity}")
        if up is not None:
            try:
                raw = read_upload(up.name, up.getvalue())
            except Exception as e:  # noqa: BLE001 - show the parser's message to the user
                st.error(f"Could not read the file: {e}")
                return
            st.caption(f"{len(raw)} row(s), {len(raw.columns)} column(s) read from {up.name}. Original source recorded on import.")
            auto = auto_map_columns(entity, list(raw.columns))
            st.markdown("**Column mapping** — matched automatically where possible; adjust if needed.")
            opts = ["— not provided —"] + list(raw.columns)
            mapping = {}
            cols = st.columns(3)
            for i, (fld, fs) in enumerate(spec.items()):
                default = opts.index(auto[fld]) if auto[fld] in opts else 0
                choice = cols[i % 3].selectbox(f"{fld}{' *' if fs.get('required') else ''}", opts, index=default,
                                               key=f"in_map_{entity}_{fld}")
                mapping[fld] = None if choice == opts[0] else choice
            _validate_and_commit(ctx, entity, apply_mapping(raw, mapping), up.name, "upload")

    with manual_tab:
        st.caption("Type or paste rows directly — they go through exactly the same validation as uploads.")
        grid = st.data_editor(template(entity).astype("object"), num_rows="dynamic", key=f"in_grid_{entity}", hide_index=True)
        grid = grid.dropna(how="all")
        if not grid.empty:
            _validate_and_commit(ctx, entity, grid, "manual-entry-grid", "grid")

    with hist_tab:
        with ctx.engine.connect() as conn:
            hist = q.import_log(conn)
        if hist.empty:
            ui.empty("No imports yet.")
        else:
            last_ok = hist[hist.status == "Committed"]
            if not last_ok.empty:
                r = last_ok.iloc[0]
                st.success(f"Latest successful import: {r.filename} → {r.entity} · {r.rows_valid} row(s) · "
                           f"{pd.Timestamp(r.uploaded_at):%b %d %H:%M} · source {r.source_id}")
            st.dataframe(hist, hide_index=True, key="in_hist")

    with future_tab:
        ui.future("No connection to any company system has been established. The table shows how authorized sources "
                  "could feed the same intake pipeline after approval.")
        st.markdown(ENTERPRISE_FEEDS)


def _validate_and_commit(ctx, entity: str, mapped: pd.DataFrame, filename: str, tag: str) -> None:
    with ctx.engine.connect() as conn:
        result = intake.preview(conn, entity, mapped)
    s = result.summary
    c = st.columns(5)
    c[0].metric("Rows", s["rows_total"])
    c[1].metric("Valid", s["rows_valid"])
    c[2].metric("Rejected", s["rows_rejected"])
    c[3].metric("Duplicates", s["rows_duplicate"])
    c[4].metric("Warnings", s["warnings"])
    if not result.issues.empty:
        st.markdown("**Validation report** (row numbers match your spreadsheet; the header is row 1)")
        st.dataframe(result.issues, hide_index=True, key=f"in_issues_{tag}",
                     column_config={"severity": st.column_config.TextColumn("severity")})
        ui.download_df(result.issues, f"validation_report_{entity}.csv", "Download validation report", key=f"in_issue_dl_{tag}")
    if result.valid.empty:
        st.warning("No valid rows to import yet.")
        return
    st.markdown("**Preview of rows that will be imported**")
    st.dataframe(result.valid.drop(columns=["_row"], errors="ignore"), hide_index=True, key=f"in_prev_{tag}")
    approve = st.checkbox(f"I have reviewed the preview and approve importing {s['rows_valid']} row(s) "
                          f"({s['rows_rejected']} rejected and {s['rows_duplicate']} duplicate row(s) will be skipped).",
                          key=f"in_ok_{tag}_{entity}")
    if st.button("Commit import", type="primary", disabled=not approve, key=f"in_commit_{tag}", icon=":material/upload:"):
        try:
            iid = intake.commit(ctx.engine, ctx.actor, result, filename)
            flash(f"Import #{iid} committed: {s['rows_valid']} row(s) added. KPIs recalculated from the new records.")
            st.rerun()
        except Exception as e:  # noqa: BLE001 - commit rolled back; show why
            st.error(f"Import rolled back — no rows were written. {e}")
