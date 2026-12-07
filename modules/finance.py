"""Module 2 — Finance & Budget Intelligence."""
from __future__ import annotations

import io

import pandas as pd
import streamlit as st

from database import queries as q
from modules import charts, ui
from modules.shell import context, flash
from services import config, forecasting, kpi_engine as k
from services.authentication import can


def _excel(df: pd.DataFrame, summary: dict) -> bytes:
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(list(summary.items()), columns=["measure", "value"]).to_excel(xw, sheet_name="Summary", index=False)
        df.to_excel(xw, sheet_name="Records", index=False)
    return buf.getvalue()


def render() -> None:
    ctx = context()
    ui.page_header("Finance & Budget Intelligence",
                   "One record per expense, commitment or forecast — replacing budget tracking by email.", ctx)
    if not ui.guard(ctx, "finance"):
        return
    a, s = ctx.actor, ctx.settings
    with ctx.engine.connect() as conn:
        kpi = k.budget_utilization(conn, a, ctx.as_of, s)
        tx_all = q.transactions(conn, a)
        monthly = k.monthly_spend(conn, a, ctx.as_of, s)
        exc = k.finance_exceptions(conn, a, ctx.as_of, s)
        vendors = q.vendors(conn, a)
    d = kpi.details

    c = st.columns(3) + st.columns(3)
    c[0].metric("Approved budget", k.money(d.get("approved")), help="Case-study fact CS-02.")
    c[1].metric("Approved actual (fiscal YTD)", k.money(d.get("actual")) if kpi.value is not None else "Unknown")
    c[2].metric("Utilization", kpi.display, help=kpi.formula)
    c[3].metric("Awaiting approval", k.money(d.get("pending_actuals", 0)) if not tx_all.empty else "Unknown")
    c[4].metric("Open commitments", k.money(d.get("commitments", 0)) if not tx_all.empty else "Unknown")
    c[5].metric("Remaining (after commitments)", k.money(d.get("remaining_after_commitments")) if kpi.value is not None else "Unknown",
                help=f"Remaining before commitments: {k.money(d.get('remaining'))}" if kpi.value is not None else None)
    st.caption(f"Plan to date: {k.money(d.get('plan_to_date')) if d.get('plan_to_date') else 'no time-phased plan supplied'} · "
               f"{d.get('year_elapsed_pct', 0):.0f}% of the fiscal year elapsed · fiscal calendar is an assumption (ASM-01).")
    ui.lineage(kpi, "fin_kpi")

    if kpi.value is None:
        ui.empty("Actual expenditure has not been supplied. Add records below or import them in the Unified Data Intake Center. "
                 + config.UNAVAILABLE_MSG)
    else:
        st.plotly_chart(charts.budget_bullet(d), key="fin_bullet", config={"displayModeBar": False})
        c1, c2 = st.columns(2)
        with c1:
            st.markdown("**Actual vs. planned expenditure (cumulative)**")
            st.plotly_chart(charts.cumulative_vs_plan(monthly, d["approved"]), key="fin_cum")
        with c2:
            st.markdown("**Monthly spending trend**")
            st.plotly_chart(charts.monthly_bars(monthly), key="fin_month")

    st.markdown("#### Records")
    f = st.columns([1.2, 1.2, 1.2, 1, 1])
    cats = f[0].multiselect("Category", config.EXPENSE_CATEGORIES, key="fin_f_cat")
    rtypes = f[1].multiselect("Record type", config.RECORD_TYPES, default=["Actual"], key="fin_f_type")
    vend = f[2].multiselect("Vendor", sorted(vendors.name) if not vendors.empty else [], key="fin_f_vendor")
    appr = f[3].multiselect("Approval", config.APPROVAL_STATUSES, key="fin_f_appr")
    use_fy = f[4].toggle("Fiscal YTD", value=True, key="fin_f_fy", help="Off = use the sidebar reporting period.")
    view = tx_all.copy()
    if not view.empty:
        start = d.get("fiscal_year_start") if use_fy else ctx.start
        if start is not None:
            view = view[view.txn_date >= pd.Timestamp(start)]
        if not use_fy:
            view = view[view.txn_date <= pd.Timestamp(ctx.end)]
        if ctx.department:
            view = view[view.department == ctx.department]
        if cats:
            view = view[view.category.isin(cats)]
        if rtypes:
            view = view[view.record_type.isin(rtypes)]
        if vend:
            view = view[view.vendor.isin(vend)]
        if appr:
            view = view[view.approval_status.isin(appr)]

    tabs = st.tabs(["Forecast & scenarios", "Records", "Category breakdown", "Add record", "Edit record", "Outstanding invoices",
                    "Exceptions", "Export"])
    with tabs[0]:
        _forecast_tab(ctx)
    tabs = tabs[1:]
    with tabs[0]:
        if view.empty:
            ui.empty("No financial records match these filters." if not tx_all.empty else config.UNAVAILABLE_MSG)
        else:
            st.caption(f"{len(view)} record(s) · total {k.money(view.amount.sum())}"
                       + (f" · department: {ctx.department}" if ctx.department else ""))
            st.dataframe(view, hide_index=True, key="fin_tbl", height=380,
                         column_config={**ui.money_cols("amount"), "txn_date": st.column_config.DateColumn("date"),
                                        "approval_requested_date": None, "created_at": None, "updated_at": st.column_config.DatetimeColumn("updated")})
    with tabs[1]:
        act = view[(view.record_type == "Actual")] if not view.empty else view
        if act.empty:
            ui.empty("No actual expenditure in the current filter.")
        else:
            st.plotly_chart(charts.category_bars(act), key="fin_cat")
    with tabs[2]:
        if not can(a, "finance.write"):
            st.info(f"The simulated role {a.role} can view but not add financial records.")
        else:
            with st.form("fin_add", clear_on_submit=True):
                st.caption("Actual, Commitment and Forecast are separate record types so nothing is double-counted.")
                r1 = st.columns(3)
                rtype = r1[0].selectbox("Record type", config.RECORD_TYPES)
                cat = r1[1].selectbox("Expense category", config.EXPENSE_CATEGORIES)
                dept = r1[2].selectbox("Department", config.DEPARTMENTS, index=1)
                r2 = st.columns(3)
                vendor = r2[0].text_input("Vendor", placeholder="Required for Actual and Commitment", key="fin_add_vendor")
                amount = r2[1].number_input("Amount (USD)", min_value=0.0, step=100.0, format="%.2f", key="fin_add_amount")
                tdate = r2[2].date_input("Transaction date", value=ctx.as_of)
                r3 = st.columns(3)
                inv = r3[0].text_input("Invoice reference", placeholder="Required for Actual", key="fin_add_invoice")
                appr_s = r3[1].selectbox("Approval status", config.APPROVAL_STATUSES, key="fin_add_approval")
                pay = r3[2].selectbox("Payment status", config.PAYMENT_STATUSES)
                desc = st.text_input("Description")
                if st.form_submit_button("Validate and save", type="primary", icon=":material/save:", key="fin_add_submit"):
                    rec = dict(record_type=rtype, category=cat, department=dept, vendor=vendor, amount=amount, txn_date=tdate,
                               invoice_ref=inv, approval_status=appr_s, payment_status=pay, description=desc, owner=a.name)
                    try:
                        with ctx.engine.begin() as conn:
                            tid = q.add_transaction(conn, a, rec)
                        flash(f"Saved {tid}. KPIs and exceptions have been recalculated.")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"Not saved — please fix: {e}")
    with tabs[3]:
        if not can(a, "finance.write"):
            st.info(f"The simulated role {a.role} cannot edit financial records.")
        elif tx_all.empty:
            ui.empty("No records to edit.")
        else:
            tid = st.selectbox("Record", tx_all.txn_id, key="fin_edit_id",
                               format_func=lambda t: f"{t} · {tx_all.set_index('txn_id').loc[t, 'description']}")
            row = tx_all.set_index("txn_id").loc[tid]
            with st.form("fin_edit"):
                r1 = st.columns(4)
                amount = r1[0].number_input("Amount", value=float(row.amount), min_value=0.0, step=100.0, format="%.2f")
                appr_s = r1[1].selectbox("Approval", config.APPROVAL_STATUSES, index=config.APPROVAL_STATUSES.index(row.approval_status))
                pay = r1[2].selectbox("Payment", config.PAYMENT_STATUSES, index=config.PAYMENT_STATUSES.index(row.payment_status)
                                      if row.payment_status in config.PAYMENT_STATUSES else 0)
                cat = r1[3].selectbox("Category", config.EXPENSE_CATEGORIES, index=config.EXPENSE_CATEGORIES.index(row.category))
                r2 = st.columns(3)
                vendor = r2[0].text_input("Vendor", value="" if pd.isna(row.vendor) else row.vendor)
                inv = r2[1].text_input("Invoice reference", value="" if pd.isna(row.invoice_ref) else row.invoice_ref)
                owner = r2[2].text_input("Record owner", value="" if pd.isna(row.owner) else row.owner)
                if st.form_submit_button("Validate and update", type="primary"):
                    try:
                        with ctx.engine.begin() as conn:
                            diff = q.update_transaction(conn, a, tid, dict(amount=amount, approval_status=appr_s, payment_status=pay,
                                                                           category=cat, vendor=vendor or None,
                                                                           invoice_ref=inv or None, owner=owner or None))
                        flash(f"Updated {tid}: {', '.join(diff) or 'no changes'}. Change recorded in the audit trail.")
                        st.rerun()
                    except ValueError as e:
                        st.error(f"Not updated — please fix: {e}")
            st.caption(f"Source: {row.source_id} · last updated {row.updated_at}")
    with tabs[4]:
        if tx_all.empty:
            ui.empty()
        else:
            out = tx_all[(tx_all.record_type == "Actual") & tx_all.payment_status.isin(["Unpaid", "Partially Paid"])].copy()
            out["age_days"] = (pd.Timestamp(ctx.as_of) - out.txn_date).dt.days
            st.caption(f"{len(out)} outstanding invoice(s) · {k.money(out.amount.sum())}")
            st.dataframe(out[["txn_id", "vendor", "invoice_ref", "amount", "txn_date", "age_days", "approval_status", "payment_status", "owner"]]
                         .sort_values("age_days", ascending=False), hide_index=True, key="fin_out",
                         column_config={**ui.money_cols("amount"), "txn_date": st.column_config.DateColumn("date")})
    with tabs[5]:
        st.caption(f"Thresholds (demonstration assumptions, editable in Settings): single-transaction limit "
                   f"{k.money(s['finance.single_txn_limit'])}; approvals overdue after {s['finance.pending_approval_days']} days; "
                   f"plan tolerance {s['finance.plan_tolerance_pct']}%.")
        ui.exception_table(exc, "fin_exc")
    with tabs[6]:
        if view.empty:
            ui.empty("Nothing to export for the current filter.")
        else:
            summary = {"Approved budget": d.get("approved"), "Approved actual FYTD": d.get("actual"),
                       "Commitments": d.get("commitments"), "Remaining": d.get("remaining"),
                       "Utilization %": None if kpi.value is None else round(kpi.value, 2),
                       "Data mode": config.MODES[ctx.mode], "Notice": config.DEMO_LABEL if ctx.is_demo else config.DISCLAIMER}
            c1, c2 = st.columns(2)
            with c1:
                ui.download_df(view, f"financial_records_{ctx.as_of}.csv", key="fin_dl_csv")
            c2.download_button("Download Excel summary", _excel(view, summary), f"financial_summary_{ctx.as_of}.xlsx",
                               mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="fin_dl_x",
                               icon=":material/table_view:")


def _forecast_tab(ctx) -> None:
    import plotly.graph_objects as go

    st.caption("Transparent projections of year-end spend — formulas shown, no black-box model. Projections are "
               "estimates, not results.")
    scen = st.slider("Scenario: change in future monthly spend", -30, 30, 0, step=5, format="%d%%", key="fc_scen",
                     help="Applied to the remaining months in the run-rate, plan and forecast methods.")
    with ctx.engine.connect() as conn:
        f = forecasting.forecast(conn, ctx.actor, ctx.as_of, ctx.settings, float(scen))
    if not f["sufficient"]:
        ui.empty(f["warning_text"])
        return
    {"critical": st.error, "warning": st.warning, "good": st.success}.get(f["warning"], st.info)(f["warning_text"])
    cols = st.columns(len(f["methods"]))
    for col, m_ in zip(cols, f["methods"]):
        col.metric(m_["method"], k.money(m_["projected"]), f"{m_['variance'] / 1e6:+.2f}M vs budget", delta_color="inverse",
                   help=m_["formula"] + " — " + m_["note"])
    c = st.columns(3)
    c[0].metric("Burn rate (last 3 months)", k.money(f["burn_rate"]) + "/mo")
    c[1].metric("Spending trend", "N/A" if f["trend"] is None else f"{f['trend']:+.1f}%",
                help="Last 3 complete months vs. the 3 before.")
    c[2].metric("Months remaining", f"{f['months_left']:.2f}")
    paths = forecasting.projection_paths(f)
    fig = go.Figure()
    act = paths[paths.series == "Actual (cumulative)"]
    fig.add_scatter(x=act.x, y=act.y, name="Actual (cumulative)", mode="lines+markers", line=dict(color=config.SERIES[0], width=2.5),
                    marker=dict(size=7), hovertemplate="%{x|%b %d}: %{y:$,.0f}")
    styles = {"A. Run-rate": ("dash", config.SERIES[1]), "B. Plan": ("dot", "rgba(138,148,166,.9)"),
              "C. Obligations floor": ("dashdot", config.SERIES[2]), "D. Forecast records": ("longdash", "#7C5CBF")}
    for name, g in paths[paths.series != "Actual (cumulative)"].groupby("series"):
        dash, color = styles.get(name, ("dash", "gray"))
        fig.add_scatter(x=g.x, y=g.y, name=name, mode="lines", line=dict(color=color, width=2, dash=dash),
                        hovertemplate="%{x|%b %d}: %{y:$,.0f}")
    fig.add_hline(y=f["approved"], line=dict(color=config.STATUS_COLORS["critical"], width=1, dash="dot"),
                  annotation_text=f"Approved budget {k.money(f['approved'])}", annotation_position="top left")
    st.plotly_chart(charts._layout(fig, 340, yfmt="$,.2s"), key="fc_chart")
    st.dataframe(pd.DataFrame(f["methods"]).assign(
        projected=lambda d: d.projected.round(0), variance=lambda d: d.variance.round(0), pct=lambda d: d.pct.round(1)),
        hide_index=True, key="fc_tbl", column_config={**ui.money_cols("projected", "variance"),
                                                     "pct": st.column_config.NumberColumn("% of budget", format="%.1f%%"),
                                                     "scenario_applies": st.column_config.CheckboxColumn("scenario applies")})
    with st.expander("Assumptions and method", icon=":material/info:"):
        st.markdown("\n".join(f"- {x}" for x in f["assumptions"]))
        st.markdown(f"- Requires at least {forecasting.MIN_MONTHS} complete months of approved actuals; "
                    f"{f['complete_months']} available.")
