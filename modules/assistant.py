"""Module 7 — Intelligent Operations Assistant (deterministic, sourced answers)."""
from __future__ import annotations

import streamlit as st

from modules import ui
from modules.shell import context
from services import assistant as svc
from services.authentication import can


def _show(ans: svc.Answer, idx: int) -> None:
    st.markdown(ans.text)
    if ans.table is not None and not ans.table.empty:
        st.dataframe(ans.table, hide_index=True, key=f"as_tbl_{idx}")
    meta = []
    if ans.sources:
        meta.append("Sources: " + ", ".join(ans.sources))
    if ans.period:
        meta.append(f"Period: {ans.period}")
    if ans.last_updated:
        meta.append(f"Data last updated: {ans.last_updated}")
    if meta:
        st.caption(" · ".join(meta))
    if ans.calculation:
        with st.expander("How this was calculated"):
            st.markdown(ans.calculation)


def render() -> None:
    ctx = context()
    ui.page_header("Intelligent Operations Assistant",
                   "Ask routine operational questions and get sourced answers from the stored records — "
                   "instead of interrupting the Director.", ctx)
    if not ui.guard(ctx, "assistant"):
        return
    st.caption("Deterministic: questions are matched to predefined, parameterized queries. No external AI model, "
               "no generated SQL, no database changes. Answers respect the simulated role "
               f"({ctx.actor.role}). Add “how is it calculated” to see the math.")
    hist_key = f"as_hist_{ctx.mode}_{ctx.actor.role}"
    history = st.session_state.setdefault(hist_key, [])

    st.markdown("**Try a question**")
    cols = st.columns(3)
    clicked = None
    for i, qtext in enumerate(svc.SUGGESTED):
        if cols[i % 3].button(qtext, key=f"as_s_{i}", width="stretch"):
            clicked = qtext
    question = st.chat_input("Ask about budget, hiring, action items, decisions or admin requests", key="as_input") or clicked
    if question:
        with ctx.engine.connect() as conn:
            ans = svc.answer(conn, ctx.actor, question, ctx.as_of)
        history.append((question, ans))

    if history and st.button("Clear conversation", key="as_clear", type="tertiary", icon=":material/delete_sweep:"):
        history.clear()
        st.rerun()
    for i, (qtext, ans) in enumerate(reversed(history)):
        with st.chat_message("user"):
            st.markdown(qtext)
        with st.chat_message("assistant", avatar=":material/insights:"):
            _show(ans, len(history) - i)
    if not history:
        ui.empty("No questions yet. Pick a suggestion above or type your own.")
    if not can(ctx.actor, "executive"):
        st.caption("Some answers are restricted for this role and will say so rather than reveal data.")
