"""Shared UI components (HTML is generated from trusted values and escaped user text)."""
from __future__ import annotations

from html import escape
from typing import Iterable

import pandas as pd
import streamlit as st

from modules.shell import Ctx, show_flash
from services import config
from services.authentication import PAGE_SCOPES, SCOPES, can
from services.kpi_engine import KPI, money

_SVG = (config.ASSETS_DIR / "logo.svg").read_text()
# Streamlit sanitizes inline <svg>/<style> in st.html, so the logo is embedded as a data-URI image.
# The intro variant animates its own arc once (CSS inside the SVG) and respects reduced-motion.
_ANIM = _SVG.replace('stroke="#14B8A6" stroke-width="5"', 'class="arc" stroke="#14B8A6" stroke-width="5"').replace(
    "<title>", "<style>.arc{stroke-dasharray:120;stroke-dashoffset:120;animation:d 1.1s ease-out .1s forwards}"
    "@keyframes d{to{stroke-dashoffset:0}}@media (prefers-reduced-motion:reduce){.arc{animation:none;stroke-dashoffset:0}}"
    "</style><title>")


def _img(svg: str, size: int = 54) -> str:
    import base64

    data = base64.b64encode(svg.encode()).decode()
    return f"<img src='data:image/svg+xml;base64,{data}' width='{size}' height='{size}' alt='Efficiency Engine logo'>"


LOGO_SVG = _img(_SVG)
LOGO_ANIMATED = _img(_ANIM)

SEVERITY_LABEL = {"critical": "Critical", "warning": "Warning", "decision": "Decision", "info": "Info",
                  "good": "On track", "na": "N/A", "neutral": "Context"}


def load_css() -> None:
    css = (config.ASSETS_DIR / "styles.css").read_text()
    st.markdown(f"<style>{css}</style>", unsafe_allow_html=True)


def pill(status: str, label: str | None = None) -> str:
    return f"<span class='ee-pill ee-pill--{escape(status)}'>{escape(label or SEVERITY_LABEL.get(status, status))}</span>"


def page_header(title: str, subtitle: str, ctx: Ctx) -> None:
    st.html(f"<div class='ee-page-head'><h2>{escape(title)}</h2></div><p class='ee-page-sub'>{escape(subtitle)}</p>")
    mode_banner(ctx)
    show_flash()


def mode_banner(ctx: Ctx) -> None:
    if ctx.is_demo:
        st.html(f"<div class='ee-banner ee-banner--demo'><b>Demonstration mode.</b> {escape(config.DEMO_LABEL)} "
                "The approved $15M budget and the baselines are case-study facts; all other records are synthetic.</div>")
    else:
        st.html("<div class='ee-banner ee-banner--factual'><b>Case-study facts only.</b> Shows only what the case study "
                "states plus records you enter. Anything not supplied is shown as unavailable — never estimated.</div>")


def guard(ctx: Ctx, page_key: str) -> bool:
    scope = PAGE_SCOPES.get(page_key)
    if can(ctx.actor, scope):
        return True
    st.html(f"<div class='ee-banner ee-banner--denied'><b>Access restricted.</b> The simulated role "
            f"<b>{escape(ctx.actor.role)}</b> cannot open this module (requires: {escape(SCOPES.get(scope, scope))}). "
            "Switch the simulated role in the sidebar to continue the demonstration.</div>")
    return False


def future(text: str) -> None:
    st.html(f"<div class='ee-banner ee-banner--future'><b>Future integration — not implemented.</b> {escape(text)}</div>")


def empty(text: str = config.UNAVAILABLE_MSG) -> None:
    st.html(f"<div class='ee-empty'>{escape(text)}</div>")


def _kpi_meta(kpi: KPI) -> str:
    d = kpi.details
    if kpi.key == "budget":
        if kpi.value is None:
            return f"Approved {money(d.get('approved'))} · actual expenditure not supplied" if d.get("approved") else "No budget record"
        return f"{money(d['actual'])} of {money(d['approved'])} · {d['year_elapsed_pct']:.0f}% of year elapsed"
    if kpi.key == "hiring":
        return "No open requisitions" if kpi.value is None else f"{int(kpi.numerator)} of {int(kpi.denominator)} open requisitions flagged"
    if kpi.value is None:
        return "No items due in this period"
    return f"{int(kpi.numerator)} of {int(kpi.denominator)} due items completed on time"


def kpi_card(kpi: KPI) -> str:
    status = kpi.status
    if kpi.value is None:
        value_html, bar = "<span class='ee-kpi__na'>N/A</span>", ""
    else:
        whole, frac = f"{kpi.value:.1f}".split(".")
        value_html = f"<span class='ee-count' style='--num:{int(whole)}'></span><span class='ee-kpi__frac'>.{frac}%</span>"
        mark = ""
        if kpi.key == "budget" and kpi.details.get("plan_to_date") and kpi.denominator:
            mark = f"<i style='--mark:{min(kpi.details['plan_to_date'] / kpi.denominator * 100, 100):.1f}%' title='Plan to date'></i>"
        bar = f"<div class='ee-kpi__bar'><span style='--w:{min(max(kpi.value, 0), 100):.1f}%'></span>{mark}</div>"
    return (f"<div class='ee-kpi ee-kpi--{status}' role='group' aria-label='{escape(kpi.name)}: {escape(kpi.display)}'>"
            f"<div class='ee-kpi__label'>{escape(kpi.name)}</div>"
            f"<div class='ee-kpi__value'>{value_html}</div>{bar}"
            f"<div class='ee-kpi__meta'>{escape(_kpi_meta(kpi))}</div>"
            f"<div style='display:flex;gap:8px;align-items:center;flex-wrap:wrap'>{pill(status, kpi.status_label)}"
            f"<span class='ee-source'>{escape(kpi.headline)}</span></div></div>")


def kpi_row(kpis: list[KPI]) -> None:
    st.html("<div class='ee-kpi-row'>" + "".join(kpi_card(x) for x in kpis) + "</div>")


def lineage(kpi: KPI, key: str) -> None:
    """'View Source / Calculation' panel for one KPI."""
    with st.popover("View source / calculation", width="stretch"):
        st.markdown(f"**{kpi.name}** — {kpi.period_label}")
        st.code(kpi.formula, language=None, wrap_lines=True)
        st.markdown(kpi.explanation)
        c1, c2 = st.columns(2)
        c1.metric(kpi.numerator_label or "Numerator", "N/A" if kpi.numerator is None else
                  (money(kpi.numerator) if kpi.key == "budget" else f"{kpi.numerator:,.0f}"))
        c2.metric(kpi.denominator_label or "Denominator", "N/A" if kpi.denominator is None else
                  (money(kpi.denominator) if kpi.key == "budget" else f"{kpi.denominator:,.0f}"))
        st.markdown("**Why this KPI:** " + kpi.why_it_matters)
        if kpi.caveats:
            st.markdown("**Caveats**\n" + "\n".join(f"- {c}" for c in kpi.caveats))
        st.markdown("**Sources:** " + (", ".join(f"`{s}`" for s in kpi.sources) or "none"))
        st.caption("Parameterized SQL")
        st.code(kpi.sql, language="sql")
        st.caption(f"Parameters: {kpi.params}")
        if not kpi.records.empty:
            st.caption(f"{len(kpi.records)} underlying record(s)")
            st.dataframe(kpi.records, hide_index=True, height=220, key=f"lin_{key}")


def chips(items: Iterable[tuple[str, str, str]]) -> None:
    """items: (value, label, status)."""
    st.html("<div class='ee-strip'>" + "".join(
        f"<div class='ee-chip ee-chip--{escape(s)}'><b>{escape(str(v))}</b><span>{escape(l)}</span></div>" for v, l, s in items) + "</div>")


def exception_table(df: pd.DataFrame, key: str, height: int | str = "auto") -> None:
    if df is None or df.empty:
        empty("No exceptions detected for the current records.")
        return
    show = df.copy()
    show.insert(0, "level", show["severity"].map(lambda s: {"critical": "🔴 Critical", "decision": "🔵 Decision",
                                                            "warning": "🟠 Warning", "info": "⚪ Info"}.get(s, s)))
    cols = [c for c in ["level", "exception", "entity_id", "detail", "owner", "date", "amount", "rule_id", "source_id"] if c in show]
    st.dataframe(show[cols], hide_index=True, width="stretch", height=height, key=key,
                 column_config={"amount": st.column_config.NumberColumn("amount", format="dollar"),
                                "date": st.column_config.DateColumn("date"),
                                "entity_id": "record", "rule_id": "rule", "source_id": "source"})


def leadership_panel(df: pd.DataFrame) -> None:
    if df is None or df.empty:
        empty("Nothing currently requires a leadership decision.")
        return
    items = []
    for _, r in df.iterrows():
        due = "No due date" if r['due'] is None or pd.isna(r['due']) else f"Due {r['due']:%b %d}"
        status = "critical" if r.overdue else "decision"
        items.append(f"<li>{pill(status, 'Overdue' if r.overdue else r.type)}<div><b>{escape(str(r['decision']))}</b>"
                     f"<span class='ee-sub'>{escape(str(r.area))} · {escape(str(r.why))} · source {escape(str(r.source_id))}</span></div>"
                     f"<span class='ee-when'>{escape(due)}</span></li>")
    st.html("<ul class='ee-list'>" + "".join(items) + "</ul>")


def insight_list(items: list[tuple[str, str]]) -> None:
    if not items:
        empty("No insights yet — add records to generate them.")
        return
    st.html("".join(f"<div class='ee-insight'>{pill(s)}<div>{escape(t)}</div></div>" for s, t in items))


def money_cols(*names: str) -> dict:
    return {n: st.column_config.NumberColumn(n.replace("_", " "), format="dollar") for n in names}


def download_df(df: pd.DataFrame, filename: str, label: str = "Download CSV", key: str | None = None) -> None:
    st.download_button(label, df.to_csv(index=False).encode("utf-8"), file_name=filename, mime="text/csv",
                       key=key or f"dl_{filename}", icon=":material/download:")
