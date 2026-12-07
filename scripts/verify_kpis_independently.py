"""Independent KPI check: recompute the three KPIs from raw tables with plain pandas (no kpi_engine code)
and compare with the app across 17 business dates and both data modes.  Run: python scripts/verify_kpis_independently.py"""
import os, sys, tempfile
from datetime import date, timedelta
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
import pandas as pd
from sqlalchemy import text

def independent(conn, as_of, start):
    tx = pd.read_sql(text("SELECT amount, txn_date, record_type, approval_status FROM financial_transactions"), conn)
    tx["txn_date"] = pd.to_datetime(tx.txn_date, format="mixed")
    bud = pd.read_sql(text("SELECT approved_amount, fiscal_year FROM budgets"), conn)
    bud = bud[bud.fiscal_year == as_of.year]
    fy0 = pd.Timestamp(as_of.year, 1, 1)
    act = tx[(tx.record_type == "Actual") & (tx.approval_status == "Approved") & (tx.txn_date >= fy0) & (tx.txn_date <= pd.Timestamp(as_of))]
    budget = None if bud.empty or act.empty else act.amount.sum() / bud.approved_amount.iloc[0] * 100
    req = pd.read_sql(text("SELECT req_id, status, next_action, next_action_due FROM recruitment_requisitions"), conn)
    apps = pd.read_sql(text("SELECT req_id, status, next_action, next_action_due FROM candidate_applications"), conn)
    req = req[req.status == "Open"]
    def bad(df):
        due = pd.to_datetime(df.next_action_due, errors="coerce", format="mixed")
        return df.next_action.isna() | (df.next_action.fillna("").str.strip() == "") | due.isna() | (due < pd.Timestamp(as_of))
    act_apps = apps[apps.status == "Active"]
    flagged_reqs = set(act_apps[bad(act_apps)].req_id)
    exc = bad(req) | req.req_id.isin(flagged_reqs)
    hiring = None if req.empty else exc.sum() / len(req) * 100
    ai = pd.read_sql(text("SELECT due_date, status, completed_date FROM action_items"), conn)
    ai["due_date"] = pd.to_datetime(ai.due_date, errors="coerce", format="mixed")
    ai["completed_date"] = pd.to_datetime(ai.completed_date, errors="coerce", format="mixed")
    due = ai[(ai.status != "Cancelled") & ai.due_date.notna() & (ai.due_date >= pd.Timestamp(start)) & (ai.due_date <= pd.Timestamp(as_of))]
    ok = (due.status == "Completed") & due.completed_date.notna() & (due.completed_date <= due.due_date)
    ontime = None if due.empty else ok.sum() / len(due) * 100
    return {"budget": budget, "hiring": hiring, "ontime": ontime}

def main():
    dates = [date(2026, 12, 7)] + [date(2026, 9, 1) + timedelta(days=7 * i) for i in range(16)]
    total = match = 0
    mismatches = []
    for d in dates:
        os.environ["EE_AS_OF"] = d.isoformat()
        import importlib
        from services import config; importlib.reload(config)
        from database import connection; importlib.reload(connection)
        from database.seed_demo_data import seed
        from services import kpi_engine as k
        from database import queries as q
        from services.authentication import Actor
        for mode in ("demo", "factual"):
            tmp = tempfile.mkdtemp()
            eng = connection.get_engine(mode, f"sqlite:///{tmp}/{mode}.db")
            connection.init_db(eng); seed(eng, mode)
            with eng.connect() as c:
                s = q.get_settings(c)
                start, end = k.reporting_period("Last 30 days", d, 1)
                app = {x.key: x.value for x in k.primary_kpis(c, Actor("x", "Director of Operations"), d, start, end, s)}
                ind = independent(c, d, start)
            for key in ("budget", "hiring", "ontime"):
                total += 1
                a, b = app.get(key), ind.get(key)
                same = (a is None and b is None) or (a is not None and b is not None and abs(a - b) < 0.05)
                match += same
                if not same:
                    mismatches.append((d, mode, key, a, b))
            if d == date(2026, 12, 7):
                print(f"{d} {mode}: app={ {k_: None if v is None else round(v, 1) for k_, v in app.items()} } independent={ {k_: None if v is None else round(v, 1) for k_, v in ind.items()} }")
            connection.dispose_all()
    print(f"KPI values compared: {total}, matching: {match}")
    for m in mismatches[:10]:
        print("MISMATCH", m)

main()
