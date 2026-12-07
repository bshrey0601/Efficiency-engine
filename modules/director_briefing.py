"""Director Briefing — the 60-second 'Director View' landing page."""
from __future__ import annotations

from html import escape

import pandas as pd
import streamlit as st

from database import queries as q
from modules import nav, ui
from modules.shell import context, flash, show_flash
from services import briefing, config, snapshots
from services.authentication import can
from services.automation import run_automations

ARROW = {"better": "▲", "worse": "▼", "neutral": "◆", "flat": "■"}


def _mini(kpi, d: dict, spark: list) -> str:
    if d and d.get("delta") is not None and abs(d["delta"]) >= 0.05:
        cls = {"better": "ee-delta--better", "worse": "ee-delta--worse"}.get(d["direction"], "")
        delta = f"<span class='{cls}'>{ARROW.get(d['direction'], '')} {d['delta']:+.1f} pts</span> vs. yesterday"
    elif d and d.get("yesterday") is not None:
        delta = "Unchanged vs. yesterday"
    else:
        delta = "No history yet"
    return (f"<div class='ee-mini'><div><div class='ee-mini__l'>{escape(kpi.name)}</div>"
            f"<div class='ee-mini__v'>{escape(kpi.display)}</div><div class='ee-mini__d'>{ui.pill(kpi.status, kpi.status_label)} "
            f"{delta}</div></div>{ui.sparkline(spark, kpi.status)}</div>")


def render() -> None:
    ctx = context()
    if not ui.guard(ctx, "briefing"):
        st.info("Your role's starting point is **Administrative Self-Service** or **My Action Items** in the sidebar.")
        return
    a = ctx.actor
    with ctx.engine.connect() as conn:
        b = briefing.build(conn, a, ctx.as_of, ctx.settings, ctx.mode)
        hist = snapshots.history(conn, 14, ctx.as_of)
    name = ctx.settings.get("director.display_name") or ""
    greeting = "Good morning" + (f", {escape(str(name))}" if name else "")
    st.html(f"<div class='ee-brief-head'><div class='ee-date'>Efficiency Engine · Director Briefing</div>"
            f"<div class='ee-date'>{greeting} · {ctx.as_of:%A, %B %d, %Y}</div>"
            f"<h2>{escape(b.headline)}</h2><div class='ee-meta'>≈ <b>{b.read_seconds}-second</b> read · generated from the "
            f"records just now · {escape(config.MODES[ctx.mode])}</div></div>")
    ui.mode_banner(ctx)
    show_flash()

    minis = []
    for kpi in b.kpis:
        series = hist[hist.kpi_key == kpi.key].sort_values("snapshot_date").value.tolist() if not hist.empty else []
        minis.append(_mini(kpi, b.deltas.get(kpi.key, {}), series))
    st.html("<div class='ee-mini-row'>" + "".join(minis) + "</div>")
    if not hist.empty and (hist.basis == "recomputed").any():
        st.caption("Trend lines: earlier days are recomputed from dated records; the hiring rate uses current requisition "
                   "records at each earlier date.")

    left, right = st.columns([1.35, 1], gap="large")
    with left:
        st.markdown(f"#### Today's priorities · top {len(b.priorities)} of {b.decision_total}")
        if b.priorities.empty:
            ui.empty("Nothing requires a leadership decision today.")
        else:
            st.html("".join(ui.priority_card(r) for r in b.priorities.to_dict("records")))
        nav.link("decisions", "Open the Decision Center to acknowledge, assign, defer or resolve →", ":material/gavel:")
    with right:
        st.markdown("#### Since yesterday")
        st.html("".join(f"<div class='ee-insight'>{ui.pill(s, {'critical': 'Attention', 'good': 'Done', 'info': 'New', 'neutral': 'Quiet'}.get(s, s))}"
                        f"<div>{escape(t)}</div></div>" for s, t in b.since_yesterday))
        st.markdown("#### Next 3 days")
        if b.upcoming:
            st.html("<ul class='ee-list'>" + "".join(
                f"<li>{ui.pill('info', kind)}<div>{escape(txt)}</div><span class='ee-when'>{d:%a %b %d}</span></li>"
                for d, kind, txt in b.upcoming) + "</ul>")
        else:
            ui.empty("Nothing due in the next three days.")
        if b.blocked:
            st.markdown("#### Blocked")
            st.html("".join(f"<div class='ee-insight'>{ui.pill('critical', 'Blocked')}<div>{escape(x)}</div></div>" for x in b.blocked))
        if b.outlook:
            st.markdown("#### Financial outlook")
            st.html(f"<div class='ee-insight'>{ui.pill(b.outlook[0] if b.outlook[0] != 'na' else 'na')}<div>{escape(b.outlook[1])}</div></div>")
            nav.link("finance", "See forecast & scenarios →", ":material/trending_up:")

    st.divider()
    c1, c2, c3 = st.columns([1, 1, 2])
    c1.download_button("Download briefing", briefing.to_markdown(b).encode(), f"morning_briefing_{ctx.as_of}.md",
                       mime="text/markdown", key="br_dl", icon=":material/download:", width="stretch")
    if can(a, "automation.run"):
        if c2.button("Send to outbox", key="br_send", icon=":material/outbox:", width="stretch",
                     help="Writes today's briefing to the notification outbox (once per day)."):
            summ = run_automations(ctx.engine, ctx.as_of, ["RPT-DAILY"], "manual", a)
            flash("Briefing added to the outbox." if summ.created else "Today's briefing is already in the outbox.")
            st.rerun()
    with c3:
        nav.link("command", "Full Operations Health Dashboard →", ":material/space_dashboard:")
    with st.expander("New here? How to use this page in 60 seconds", icon=":material/school:"):
        st.markdown("""
1. **Read the headline.** It says how many items need you today and how the three KPIs stand.
2. **Check the three health cards.** The arrow shows the change since yesterday; the line shows 14 days.
3. **Work the priorities.** They're ranked by a transparent score (severity + urgency + impact). Act on them in the Decision Center.
4. **Skim 'Since yesterday' and 'Next 3 days'.** That replaces most status questions.
5. **Need detail?** The full dashboard, the modules and the assistant are one click away. Nothing here is estimated — missing data shows as unavailable.
""")
