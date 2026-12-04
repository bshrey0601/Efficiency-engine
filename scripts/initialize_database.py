"""Initialize the database(s), optionally reset them, export schema.sql and write input templates.

Examples
--------
python scripts/initialize_database.py                    # create + seed both modes if empty
python scripts/initialize_database.py --reset            # drop, recreate and re-seed both modes
python scripts/initialize_database.py --mode demo        # one mode only
python scripts/initialize_database.py --export-schema    # regenerate database/schema.sql from the models
python scripts/initialize_database.py --write-templates  # regenerate data/input_templates and sample files
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.schema import CreateIndex, CreateTable  # noqa: E402

from database.connection import ensure_ready, reset_database  # noqa: E402
from database.models import metadata  # noqa: E402
from services import config  # noqa: E402
from services.validation import SPECS, sample, template  # noqa: E402


def export_schema() -> Path:
    engine = create_engine("sqlite://")
    lines = ["-- Efficiency Engine schema (generated from database/models.py — do not edit by hand).",
             "-- Dialect: SQLite. The same models create the PostgreSQL schema via SQLAlchemy.", ""]
    for table in metadata.sorted_tables:
        lines.append(str(CreateTable(table).compile(engine)).strip() + ";\n")
        for idx in table.indexes:
            lines.append(str(CreateIndex(idx).compile(engine)).strip() + ";\n")
    out = ROOT / "database" / "schema.sql"
    out.write_text("\n".join(lines))
    return out


def write_templates() -> None:
    tdir = ROOT / "data" / "input_templates"
    sdir = ROOT / "data" / "synthetic_demo"
    tdir.mkdir(parents=True, exist_ok=True)
    sdir.mkdir(parents=True, exist_ok=True)
    for entity in SPECS:
        template(entity).to_csv(tdir / f"{entity}_template.csv", index=False)
        sample(entity).to_csv(sdir / f"{entity}_example.csv", index=False)
    # A deliberately invalid file for demonstrating validation errors.
    import pandas as pd

    pd.DataFrame([
        {"txn_date": "2026-11-30", "record_type": "Actual", "category": "Facilities", "vendor": "Brightline Facilities",
         "amount": "12,400.00", "invoice_ref": "INV-BRI-9001", "approval_status": "Approved", "department": "Facilities & Administration"},
        {"txn_date": "not a date", "record_type": "Actual", "category": "Facilities", "vendor": "Brightline Facilities",
         "amount": "800", "invoice_ref": "INV-BRI-9002", "approval_status": "Approved", "department": ""},
        {"txn_date": "2026-11-29", "record_type": "Actual", "category": "Catering", "vendor": "", "amount": "-50",
         "invoice_ref": "", "approval_status": "Maybe", "department": ""},
        {"txn_date": "2026-11-30", "record_type": "Actual", "category": "Facilities", "vendor": "Brightline Facilities",
         "amount": "12400", "invoice_ref": "INV-BRI-9001", "approval_status": "Approved", "department": ""},
    ]).to_csv(sdir / "financial_transactions_with_errors.csv", index=False)
    (sdir / "README.md").write_text(
        f"# Synthetic demonstration files\n\n{config.DEMO_LABEL}\n\n"
        "- `*_example.csv` — one example row per dataset (delete the example row before a real import).\n"
        "- `financial_transactions_with_errors.csv` — four rows: 1 valid, 2 rejected (bad date; unknown category, "
        "negative amount, missing vendor/invoice, invalid approval) and 1 duplicate of row 2 — use it to demonstrate validation.\n")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mode", choices=["demo", "factual", "both"], default="both")
    p.add_argument("--reset", action="store_true")
    p.add_argument("--export-schema", action="store_true")
    p.add_argument("--write-templates", action="store_true")
    a = p.parse_args()
    if a.export_schema:
        print(f"Wrote {export_schema()}")
    if a.write_templates:
        write_templates()
        print("Wrote data/input_templates and data/synthetic_demo")
    if a.export_schema or a.write_templates:
        return
    modes = ["demo", "factual"] if a.mode == "both" else [a.mode]
    for mode in modes:
        (reset_database if a.reset else ensure_ready)(mode)
        print(f"{config.MODES[mode]}: ready ({'reset' if a.reset else 'created if missing'})")


if __name__ == "__main__":
    main()
