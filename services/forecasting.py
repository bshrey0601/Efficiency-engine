"""Predictive financial intelligence with transparent, explainable methods.

No black-box model. Four simple projections of year-end spend are shown side by side,
each with its formula, so leadership can see how sensitive the outlook is:

  A. Run-rate     actual YTD + average monthly burn (last 3 complete months) × months remaining
  B. Plan         actual YTD + remaining time-phased plan
  C. Obligations  actual YTD + actuals awaiting approval + open commitments   (a floor, not a forecast)
  D. Forecasts    actual YTD + forecast records dated after today            (only if forecasts exist)

Scenario: a % change applied to future spend in A and B (not to C, which is already committed).
Early warning: any projection above the approved budget → "Overspend risk"; above 95% → "Watch".
At least 3 complete months of approved actuals are required; otherwise the projection
is reported as unavailable rather than guessed.
"""
from __future__ import annotations

import calendar
from datetime import date

import pandas as pd
from sqlalchemy import Connection

from database import queries as q
from services import config, kpi_engine as k
from services.authentication import Actor

MIN_MONTHS = 3


def forecast(conn: Connection, actor: Actor, as_of: date, settings: dict, scenario_pct: float = 0.0) -> dict:
    fy_start, fy_end = k.fiscal_year_bounds(as_of, int(settings.get("fiscal_year_start_month", 1)))
    bud = q.budget(conn, actor, fy_start.year)
    out = dict(sufficient=False, fy_start=fy_start, fy_end=fy_end, approved=None, methods=[], warning="na",
               warning_text=config.UNAVAILABLE_MSG, assumptions=[], monthly=pd.DataFrame(), scenario_pct=scenario_pct,
               burn_rate=None, trend=None, complete_months=0)
    if bud is None:
        out["warning_text"] = "No approved budget is recorded for this fiscal year."
        return out
    approved = float(bud["approved_amount"])
    out["approved"] = approved
    tx = q.frame(conn, "SELECT txn_date, amount, record_type, approval_status FROM financial_transactions "
                       "WHERE txn_date >= :s AND txn_date <= :e", {"s": fy_start, "e": fy_end})
    act = tx[(tx.record_type == "Actual") & (tx.approval_status == "Approved") & (tx.txn_date <= pd.Timestamp(as_of))] \
        if not tx.empty else tx
    month_start = as_of.replace(day=1)
    months = pd.date_range(fy_start, month_start, freq="MS")
    by_month = act.groupby(act.txn_date.dt.to_period("M").dt.to_timestamp())["amount"].sum() if not act.empty else pd.Series(dtype=float)
    monthly = pd.DataFrame({"month": months})
    monthly["actual"] = monthly.month.map(by_month).fillna(0.0)
    complete = monthly[monthly.month < pd.Timestamp(month_start)]
    # Months with no recorded actuals before the first record are treated as "not tracked", not zero spend.
    tracked = complete[complete.month >= by_month.index.min()] if not by_month.empty else complete.iloc[0:0]
    out["complete_months"] = len(tracked)
    out["monthly"] = monthly
    actual_ytd = float(act.amount.sum()) if not act.empty else 0.0
    out["actual_ytd"] = actual_ytd
    if len(tracked) < MIN_MONTHS:
        out["warning_text"] = (f"Year-end projection needs at least {MIN_MONTHS} complete months of approved actual "
                               f"expenditure; {len(tracked)} available. {config.UNAVAILABLE_MSG}")
        return out
    out["sufficient"] = True
    last3 = tracked.tail(3).actual
    burn = float(last3.mean())
    out["burn_rate"] = burn
    prev3 = tracked.iloc[-6:-3].actual if len(tracked) >= 6 else None
    out["trend"] = None if prev3 is None or prev3.mean() == 0 else (burn / float(prev3.mean()) - 1) * 100
    days_in_month = calendar.monthrange(as_of.year, as_of.month)[1]
    frac_left = (days_in_month - as_of.day) / days_in_month
    future_months = pd.date_range(month_start, fy_end, freq="MS")[1:]
    months_left = frac_left + len(future_months)
    out["months_left"] = months_left
    s = 1 + scenario_pct / 100
    plan = q.plan_lines(conn, actor, bud["budget_id"])
    pending = float(tx[(tx.record_type == "Actual") & (tx.approval_status == "Pending")].amount.sum()) if not tx.empty else 0.0
    commitments = float(tx[(tx.record_type == "Commitment") & (tx.approval_status != "Rejected")].amount.sum()) if not tx.empty else 0.0
    forecasts = float(tx[(tx.record_type == "Forecast") & (tx.txn_date > pd.Timestamp(as_of))].amount.sum()) if not tx.empty else 0.0

    def method(name, projected, formula, note, scenario_applies):
        return dict(method=name, projected=projected, variance=projected - approved, pct=projected / approved * 100,
                    formula=formula, note=note, scenario_applies=scenario_applies)

    methods = [method("A. Run-rate", actual_ytd + burn * months_left * s,
                      f"{k.money(actual_ytd)} + {k.money(burn)}/month × {months_left:.2f} months"
                      + (f" × {s:.2f}" if scenario_pct else ""),
                      "Assumes the last three months' pace continues.", True)]
    if not plan.empty:
        pl = plan.set_index("period_month").planned_amount
        cur = float(pl.get(pd.Timestamp(month_start), 0.0)) * frac_left
        rest = float(sum(pl.get(mm, 0.0) for mm in future_months))
        methods.append(method("B. Plan", actual_ytd + (cur + rest) * s,
                              f"{k.money(actual_ytd)} + remaining plan {k.money(cur + rest)}" + (f" × {s:.2f}" if scenario_pct else ""),
                              "Assumes the rest of the year follows the time-phased plan.", True))
    methods.append(method("C. Obligations floor", actual_ytd + pending + commitments,
                          f"{k.money(actual_ytd)} + pending {k.money(pending)} + commitments {k.money(commitments)}",
                          "Spend already committed; real year-end spend will be at least this (assuming commitments are not yet invoiced).",
                          False))
    if forecasts:
        methods.append(method("D. Forecast records", actual_ytd + forecasts * s,
                              f"{k.money(actual_ytd)} + forecasts {k.money(forecasts)}" + (f" × {s:.2f}" if scenario_pct else ""),
                              "Uses the forecast records entered by Finance.", True))
    out["methods"] = methods
    worst = max(x["projected"] for x in methods)
    if worst > approved:
        out["warning"], out["warning_text"] = "critical", (
            f"Overspend risk: the highest projection ({k.money(worst)}) exceeds the approved budget by {k.money(worst - approved)}.")
    elif worst > approved * 0.95:
        out["warning"], out["warning_text"] = "warning", (
            f"Watch: the highest projection is {worst / approved * 100:.1f}% of the approved budget.")
    else:
        out["warning"], out["warning_text"] = "good", (
            f"All projections land within budget (highest {worst / approved * 100:.1f}% of {k.money(approved)}).")
    out["assumptions"] = [
        f"Burn rate = average approved actual spend of the last {MIN_MONTHS} complete months ({k.money(burn)}/month).",
        f"Months remaining = {months_left:.2f} (rest of {as_of:%B} plus {len(future_months)} full month(s)).",
        "Commitments are assumed not yet invoiced, so they are added to actuals without double counting.",
        "Fiscal year = calendar year (assumption ASM-01). Projections are estimates, not results.",
    ] + ([f"Scenario: future spend changed by {scenario_pct:+.0f}% in methods A, B and D."] if scenario_pct else [])
    return out


def projection_paths(f: dict) -> pd.DataFrame:
    """Cumulative actual by month plus straight-line paths to each projected year-end (for charting)."""
    if not f.get("sufficient"):
        return pd.DataFrame()
    m = f["monthly"].copy()
    m["cumulative"] = m.actual.cumsum()
    end = pd.Timestamp(f["fy_end"])
    start_point = (pd.Timestamp(config.today()), f["actual_ytd"])
    rows = [dict(series="Actual (cumulative)", x=r.month + pd.offsets.MonthEnd(0), y=r.cumulative) for r in m.itertuples()]
    rows[-1]["x"] = start_point[0]
    for meth in f["methods"]:
        rows += [dict(series=meth["method"], x=start_point[0], y=start_point[1]),
                 dict(series=meth["method"], x=end, y=meth["projected"])]
    return pd.DataFrame(rows)
