"""Standalone automation runner for an EXTERNAL scheduler (cron, Task Scheduler, cloud scheduler, Power Automate).

Streamlit is not a scheduler. Call this script on a schedule; each run is logged in
`automation_runs` with triggered_by = 'scheduler' (or the value of --triggered-by).

Exit codes: 0 = all rules succeeded, 1 = at least one rule failed, 2 = could not start.

Examples
--------
python scripts/run_automations.py --mode demo
python scripts/run_automations.py --mode factual --rules ACT-OVERDUE ACT-WEEKLY
python scripts/run_automations.py --mode demo --as-of 2026-12-07 --json
"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["demo", "factual"], default="demo")
    p.add_argument("--rules", nargs="*", help="Rule IDs to run (default: all enabled rules)")
    p.add_argument("--as-of", help="Business date YYYY-MM-DD (default: today)")
    p.add_argument("--triggered-by", default="scheduler")
    p.add_argument("--json", action="store_true", help="Print a JSON summary")
    a = p.parse_args()
    try:
        from database.connection import ensure_ready
        from services.automation import run_automations

        engine = ensure_ready(a.mode)
        as_of = date.fromisoformat(a.as_of) if a.as_of else None
        summary = run_automations(engine, as_of, a.rules, a.triggered_by)
    except Exception as exc:  # noqa: BLE001
        print(f"Automation runner could not start: {exc}", file=sys.stderr)
        return 2
    result = {
        "run_group": summary.run_group, "as_of": str(summary.as_of), "mode": a.mode,
        "rules": len(summary.results), "notifications_created": summary.created,
        "duplicates_suppressed": summary.suppressed, "failed_rules": summary.failed,
        "details": [r.__dict__ for r in summary.results],
    }
    if a.json:
        print(json.dumps(result, indent=2, default=str))
    else:
        print(f"{summary.run_group}: {len(summary.results)} rules, {summary.created} new notifications, "
              f"{summary.suppressed} duplicates suppressed, {summary.failed} failed")
        for r in summary.results:
            if r.status != "Success":
                print(f"  FAILED {r.rule_id} after {r.attempts} attempt(s): {r.error}")
    return 1 if summary.failed else 0


if __name__ == "__main__":
    sys.exit(main())
