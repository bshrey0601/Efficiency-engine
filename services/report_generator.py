"""Executive report engine: build once, render to Markdown, PDF (ReportLab), Excel (openpyxl) and CSV.

Every line in a report carries one of four labels so a reader can tell
verified facts from calculations, simulated records and recommendations.
"""
from __future__ import annotations

import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta

import pandas as pd
from sqlalchemy import Connection

from database import queries as q
from services import config, kpi_engine as k
from services.authentication import Actor, can

LABELS = {
    "fact": "[Case-study fact]",
    "calc": "[Calculated]",
    "sim": "[Simulated record]",
    "rec": "[Recommendation]",
    "assumption": "[Assumption]",
}

REPORT_TYPES = {
    "daily": ("Daily Operational Brief", "Last 7 days", ["kpis", "leaders", "actions", "finance", "recruitment"]),
    "weekly": ("Weekly Operations Report", "Last 7 days", ["kpis", "changes", "leaders", "finance", "recruitment", "actions"]),
    "monthly": ("Monthly Leadership Report", "Last 30 days", ["kpis", "changes", "leaders", "finance", "recruitment", "actions", "quality"]),
    "financial": ("Financial Summary", "Fiscal year to date", ["kpis:budget", "finance", "quality"]),
    "recruitment": ("Recruitment Pipeline Summary", "Last 30 days", ["kpis:hiring", "recruitment", "pipeline"]),
    "meetings": ("Meeting & Action-Item Summary", "Last 30 days", ["kpis:ontime", "actions", "decisions_log"]),
    "exceptions": ("Leadership Exception Report", "Last 7 days", ["leaders", "finance", "recruitment", "actions"]),
}

# ---------------------------------------------------------------------------
# Case-study executive summary (deliverable 3) — must stay at or under 200 words.
# ---------------------------------------------------------------------------
EXEC_SUMMARY_TITLE = "Executive Summary — Standardizing Operations Information (30-Day Plan)"
EXEC_SUMMARY = """\
**The #1 bottleneck** is fragmented operational information with no standardized intake. The $15 million budget is tracked by email, candidate data for three open roles sits in unlinked spreadsheets, and action items live in meeting notes. As a result, you act as the department's manual information gatekeeper: about 10 hours a week answering routine questions, plus five weekly status meetings held mainly to collect updates.

**Recommendation 1 — Standardize intake and documentation (Days 1–15).** Introduce one template per workflow (financial records, requisitions, action items, and vendor-setup, billing-status and system-access requests), name a data owner for each, and publish self-service answers for the three topics behind 60% of inquiries.

**Recommendation 2 — Pilot automated tracking and an Operations Health Dashboard (Days 10–30).** Centralize action items with owners and due dates, automate reminders, and report three KPIs — budget utilization, hiring exceptions and on-time completion — so only exceptions reach you.

**Within 30 days**, leadership gains self-serve visibility, can retire routine status meetings in favor of a weekly exception summary, and can measure the hours returned to strategic decisions instead of assuming them."""


def word_count(text: str) -> int:
    plain = re.sub(r"[*_#>`]", "", text)
    return len(re.findall(r"[A-Za-z0-9$%][\w$%.,'’/-]*", plain))


@dataclass
class Report:
    key: str
    title: str
    mode: str
    period_label: str
    start: date
    end: date
    generated_at: datetime
    overview: list[tuple[str, str]] = field(default_factory=list)
    kpis: list[k.KPI] = field(default_factory=list)
    changes: list[tuple[str, int]] = field(default_factory=list)
    leaders: pd.DataFrame = field(default_factory=pd.DataFrame)
    finance: pd.DataFrame = field(default_factory=pd.DataFrame)
    recruitment: pd.DataFrame = field(default_factory=pd.DataFrame)
    actions: pd.DataFrame = field(default_factory=pd.DataFrame)
    pipeline: pd.DataFrame = field(default_factory=pd.DataFrame)
    decisions_log: pd.DataFrame = field(default_factory=pd.DataFrame)
    quality: pd.DataFrame = field(default_factory=pd.DataFrame)
    recommendations: list[str] = field(default_factory=list)
    sources: pd.DataFrame = field(default_factory=pd.DataFrame)
    limitations: list[str] = field(default_factory=list)
    withheld: list[str] = field(default_factory=list)

    @property
    def data_label(self) -> str:
        return LABELS["sim"] if self.mode == "demo" else "[Verified/entered record]"


def _recommendations(r: Report) -> list[str]:
    recs = []
    if not r.leaders.empty:
        overdue = r.leaders[r.leaders["overdue"]]
        if len(overdue):
            recs.append(f"Clear {len(overdue)} overdue leadership item(s) first, starting with: {overdue.iloc[0]['decision']}.")
        recs.append(f"Hold one 20-minute decision review for the {len(r.leaders)} leadership item(s) instead of a status meeting.")
    if not r.finance.empty:
        dup = r.finance[r.finance.exception == "Duplicate invoice"]
        if len(dup):
            recs.append(f"Place a payment hold on {', '.join(dup.entity_id.astype(str).unique()[:3])} until Finance confirms the duplicate invoice.")
        appr = r.finance[r.finance.exception == "Overdue approval"]
        if len(appr):
            recs.append(f"Ask approvers to clear {len(appr)} overdue approval(s) to avoid late-payment risk.")
    if not r.recruitment.empty:
        miss = r.recruitment[r.recruitment.exception.isin(["Missing next action", "Missing recruitment owner"])]
        if len(miss):
            recs.append(f"Assign an owner and a dated next action to {miss.entity_id.nunique()} requisition(s) or candidate(s) with gaps.")
    if not r.actions.empty and "status" in r.actions:
        blocked = r.actions[r.actions.status == "Blocked"]
        if len(blocked):
            recs.append(f"Unblock {len(blocked)} task(s); escalate those flagged for leadership.")
    if not recs:
        recs.append("No exceptions require action. Keep owners updating records before the weekly digest.")
    return recs


def build_report(conn: Connection, actor: Actor, key: str, mode: str, as_of: date | None = None,
                 period_label: str | None = None) -> Report:
    from services.authentication import require

    require(actor, "reports")
    as_of = as_of or config.today()
    title, default_period, sections = REPORT_TYPES[key]
    period_label = period_label or default_period
    settings = q.get_settings(conn)
    start, end = k.reporting_period(period_label, as_of, int(settings.get("fiscal_year_start_month", 1)))
    r = Report(key, title, mode, period_label, start, end, config.now())

    all_kpis = k.primary_kpis(conn, actor, as_of, start, end, settings)
    wanted = [s.split(":", 1)[1] for s in sections if s.startswith("kpis:")]
    r.kpis = [x for x in all_kpis if not wanted or x.key in wanted] if any(s.startswith("kpis") for s in sections) else []

    fin_ok = can(actor, "finance.read")  # least privilege: executive scope alone does not expose finance detail
    rec_ok = can(actor, "recruitment.read") or can(actor, "executive")
    act_ok = can(actor, "meetings.read") or can(actor, "executive")
    fin = k.finance_exceptions(conn, actor, as_of, settings) if fin_ok else pd.DataFrame(columns=k.EXC_COLUMNS)
    rec = k.recruitment_exceptions(conn, actor, as_of, settings) if rec_ok else pd.DataFrame(columns=k.EXC_COLUMNS)
    act = k.action_exceptions(conn, actor, as_of, settings) if act_ok else pd.DataFrame(columns=k.EXC_COLUMNS)
    leaders = k.leadership_queue(conn, actor, as_of, settings)
    support = k.supporting_measures(conn, actor, as_of, start, end)
    r.overview = k.insights(all_kpis, fin, rec, act, leaders, support)
    for name, ok in (("financial", fin_ok), ("recruitment", rec_ok), ("action-item", act_ok)):
        if not ok:
            r.withheld.append(f"{name} detail withheld for role {actor.role}")

    if "changes" in sections:
        r.changes = k.changes_since(conn, as_of - timedelta(days=7), as_of)
    if "leaders" in sections:
        r.leaders = leaders
    if "finance" in sections:
        r.finance = fin
    if "recruitment" in sections:
        r.recruitment = rec
    if "actions" in sections and act_ok:
        items = q.action_items(conn, actor)
        open_items = items[items.status.isin(config.OPEN_TASK_STATUSES)].copy()
        open_items["overdue"] = open_items.due_date.notna() & (open_items.due_date < pd.Timestamp(as_of))
        r.actions = open_items[["action_id", "title", "owner", "priority", "status", "due_date", "overdue", "blocker",
                                "requires_leadership", "source_id"]].sort_values(["overdue", "due_date"], ascending=[False, True])
    if "pipeline" in sections and rec_ok:
        r.pipeline = q.applications(conn, actor)
    if "decisions_log" in sections and act_ok:
        r.decisions_log = q.decisions(conn, actor)
    if "quality" in sections:
        r.quality = k.data_quality(conn)
    r.quality = r.quality if not r.quality.empty else k.data_quality(conn)
    r.recommendations = _recommendations(r)

    used = set()
    for x in r.kpis:
        used |= set(x.sources)
    for df in (r.finance, r.recruitment, r.actions, r.leaders):
        if not df.empty and "source_id" in df:
            used |= set(df.source_id.dropna().astype(str))
    used |= {"CS-01", "CS-02", "CS-03", "CS-04", "CS-05"}
    src = q.sources(conn)
    r.sources = src[src.source_id.isin(used)][["source_id", "category", "title", "reference", "location", "verification_status"]]

    r.limitations = []
    if mode == "demo":
        r.limitations.append(config.DEMO_LABEL)
    r.limitations += [
        "Case-study facts are as stated by the case study and have not been independently verified.",
        "Thresholds, fiscal calendar and KPI status bands are demonstration assumptions (ASM-01).",
        "Notifications are generated into a local outbox; no external messages are sent.",
    ]
    for x in all_kpis:
        if x.value is None:
            r.limitations.append(f"{x.name} is N/A: {x.explanation}")
    r.limitations += r.withheld
    return r


# ---------------------------------------------------------------------------
# Renderers
# ---------------------------------------------------------------------------
def _fmt(v) -> str:
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NaT:
        return ""
    if isinstance(v, pd.Timestamp):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, (date, datetime)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float):
        return f"{v:,.2f}"
    return str(v)


def _table_md(df: pd.DataFrame, cols: list[str], limit: int = 25) -> str:
    if df is None or df.empty:
        return "_None._\n"
    cols = [c for c in cols if c in df.columns]
    lines = ["| " + " | ".join(c.replace("_", " ").title() for c in cols) + " |",
             "|" + "---|" * len(cols)]
    for _, row in df.head(limit).iterrows():
        lines.append("| " + " | ".join(_fmt(row[c]).replace("|", "/").replace("\n", " ") for c in cols) + " |")
    if len(df) > limit:
        lines.append(f"\n_{len(df) - limit} more row(s) in the Excel/CSV export._")
    return "\n".join(lines) + "\n"


EXC_COLS = ["severity", "exception", "entity_id", "detail", "owner", "date"]


def to_markdown(r: Report) -> str:
    out = [f"# {r.title}", "",
           f"**Reporting period:** {r.period_label} ({r.start:%b %d, %Y} – {r.end:%b %d, %Y})  ",
           f"**Generated:** {r.generated_at:%Y-%m-%d %H:%M}  ",
           f"**Data mode:** {config.MODES[r.mode]}", "",
           f"> {config.DISCLAIMER}", ""]
    if r.mode == "demo":
        out += [f"> **{config.DEMO_LABEL}**", ""]
    out += ["Labels: " + " · ".join(LABELS.values()), "", "## Executive overview", ""]
    out += [f"- {LABELS['calc']} {text}" for _, text in r.overview] or ["- No insights available."]
    if r.kpis:
        out += ["", "## Primary KPIs", "", "| KPI | Value | Status | Detail | Sources |", "|---|---|---|---|---|"]
        for x in r.kpis:
            out.append(f"| {x.name} | {LABELS['calc']} {x.display} | {x.status_label} | {x.headline} | {', '.join(x.sources)} |")
        out += ["", "Formulas:"] + [f"- **{x.name}:** {x.formula}" for x in r.kpis]
    if r.changes:
        out += ["", "## What changed in the last 7 days", ""] + [f"- {LABELS['calc']} {lbl}: {n}" for lbl, n in r.changes]
    if not r.leaders.empty or "leaders" in REPORT_TYPES[r.key][2]:
        out += ["", "## Decisions required", "", _table_md(r.leaders, ["decision", "type", "area", "due", "owner", "why"])]
    if "finance" in REPORT_TYPES[r.key][2]:
        out += ["## Financial exceptions", "", _table_md(r.finance, EXC_COLS + ["amount"])]
    if "recruitment" in REPORT_TYPES[r.key][2]:
        out += ["## Recruitment exceptions", "", _table_md(r.recruitment, EXC_COLS)]
    if not r.pipeline.empty:
        out += ["## Pipeline", "", _table_md(r.pipeline, ["candidate_id", "role", "stage", "status", "next_action", "next_action_due"])]
    if "actions" in REPORT_TYPES[r.key][2]:
        out += ["## Outstanding action items", "", _table_md(r.actions, ["action_id", "title", "owner", "status", "due_date", "overdue"])]
    if not r.decisions_log.empty:
        out += ["## Decision log", "", _table_md(r.decisions_log, ["title", "status", "area", "due_date", "outcome"])]
    out += ["## Recommended next actions", ""] + [f"- {LABELS['rec']} {x}" for x in r.recommendations]
    out += ["", "## Data freshness and quality", "",
            _table_md(r.quality, ["dataset", "records", "completeness", "latest_update", "issues"])]
    out += ["## Data-quality limitations", ""] + [f"- {x}" for x in r.limitations]
    out += ["", "## Source references", "", _table_md(r.sources, ["source_id", "category", "title", "location", "reference"], 60)]
    return "\n".join(out)


def to_excel(r: Report) -> bytes:
    buf = io.BytesIO()
    summary = pd.DataFrame(
        [("Report", r.title), ("Reporting period", f"{r.start} to {r.end} ({r.period_label})"),
         ("Generated", f"{r.generated_at:%Y-%m-%d %H:%M}"), ("Data mode", config.MODES[r.mode]),
         ("Notice", config.DISCLAIMER)] + ([("Demo data", config.DEMO_LABEL)] if r.mode == "demo" else [])
        + [(f"Insight {i + 1} {LABELS['calc']}", t) for i, (_, t) in enumerate(r.overview)]
        + [(f"Recommendation {i + 1}", t) for i, t in enumerate(r.recommendations)],
        columns=["Item", "Value"])
    kpis = pd.DataFrame([dict(kpi=x.name, value_pct=None if x.value is None else round(x.value, 2), display=x.display,
                              status=x.status_label, numerator=x.numerator, denominator=x.denominator, headline=x.headline,
                              formula=x.formula, period=x.period_label, sources=", ".join(x.sources)) for x in r.kpis])
    sheets = {"Summary": summary, "KPIs": kpis, "Decisions Required": r.leaders, "Finance Exceptions": r.finance,
              "Recruitment Exceptions": r.recruitment, "Action Items": r.actions, "Pipeline": r.pipeline,
              "Decision Log": r.decisions_log, "Changes (7 days)": pd.DataFrame(r.changes, columns=["measure", "count"]),
              "Data Quality": r.quality, "Sources": r.sources,
              "Limitations": pd.DataFrame({"limitation": r.limitations})}
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        for name, df in sheets.items():
            if df is None or (df.empty and name not in ("Summary", "KPIs", "Limitations")):
                continue
            out = df.copy()
            for c in out.columns:
                if pd.api.types.is_datetime64_any_dtype(out[c]):
                    out[c] = out[c].dt.tz_localize(None) if getattr(out[c].dt, "tz", None) else out[c]
            out.to_excel(xw, sheet_name=name[:31], index=False)
            ws = xw.sheets[name[:31]]
            from openpyxl.styles import Font, PatternFill

            for cell in ws[1]:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="0B1F3A")
            for col in ws.columns:
                width = max((len(str(c.value)) if c.value is not None else 0) for c in col)
                ws.column_dimensions[col[0].column_letter].width = min(max(12, width + 2), 70)
            ws.freeze_panes = "A2"
    return buf.getvalue()


def to_csv(r: Report) -> bytes:
    rows = [dict(section="meta", item="report", value=r.title, status="", source=""),
            dict(section="meta", item="period", value=f"{r.start} to {r.end}", status=r.period_label, source=""),
            dict(section="meta", item="data_mode", value=config.MODES[r.mode], status="", source="")]
    for x in r.kpis:
        rows.append(dict(section="kpi", item=x.name, value=x.display, status=x.status_label, source=";".join(x.sources)))
    for lbl, n in r.changes:
        rows.append(dict(section="change_7d", item=lbl, value=n, status="", source="calculated"))
    for name, df in (("decision_required", r.leaders), ("finance_exception", r.finance),
                     ("recruitment_exception", r.recruitment)):
        for _, e in (df if df is not None else pd.DataFrame()).iterrows():
            item = e.get("decision", e.get("exception", ""))
            rows.append(dict(section=name, item=item, value=e.get("detail", e.get("why", "")),
                             status=e.get("severity", e.get("type", "")), source=e.get("source_id", "")))
    for _, a in r.actions.iterrows() if not r.actions.empty else []:
        rows.append(dict(section="action_item", item=f"{a.action_id} {a.title}", value=_fmt(a.due_date),
                         status=a.status + (" (overdue)" if a.overdue else ""), source=a.source_id))
    for t in r.recommendations:
        rows.append(dict(section="recommendation", item="", value=t, status="", source="rule-generated"))
    for t in r.limitations:
        rows.append(dict(section="limitation", item="", value=t, status="", source=""))
    return pd.DataFrame(rows).to_csv(index=False).encode("utf-8")


def to_pdf(r: Report) -> bytes:
    from reportlab.lib import colors
    from reportlab.lib.enums import TA_LEFT
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
    from xml.sax.saxutils import escape

    navy = colors.HexColor(config.NAVY)
    teal = colors.HexColor("#0E9F8E")
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.7 * inch, rightMargin=0.7 * inch,
                            topMargin=0.7 * inch, bottomMargin=0.7 * inch, title=r.title, author=config.APP_NAME)
    ss = getSampleStyleSheet()
    h1 = ParagraphStyle("h1", parent=ss["Title"], textColor=navy, alignment=TA_LEFT, fontSize=20, spaceAfter=4)
    h2 = ParagraphStyle("h2", parent=ss["Heading2"], textColor=navy, fontSize=13, spaceBefore=10, spaceAfter=4)
    body = ParagraphStyle("body", parent=ss["BodyText"], fontSize=9.5, leading=12.5)
    small = ParagraphStyle("small", parent=body, fontSize=8, leading=10, textColor=colors.HexColor("#4A5568"))
    cell = ParagraphStyle("cell", parent=body, fontSize=7.8, leading=9.5)

    def P(text, style=body):
        return Paragraph(escape(str(text)), style)

    def table(df: pd.DataFrame, cols: list[str], widths: list[float], limit: int = 20):
        if df is None or df.empty:
            return [P("None.", small)]
        cols = [c for c in cols if c in df.columns]
        data = [[P(c.replace("_", " ").title(), ParagraphStyle("th", parent=cell, textColor=colors.white)) for c in cols]]
        for _, row in df.head(limit).iterrows():
            data.append([P(_fmt(row[c]), cell) for c in cols])
        t = Table(data, colWidths=[w * inch for w in widths[:len(cols)]], repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), navy), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F2F5F9")]),
                               ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E0"))]))
        out = [t]
        if len(df) > limit:
            out.append(P(f"{len(df) - limit} more row(s) in the Excel/CSV export.", small))
        return out

    story = [P(r.title, h1),
             P(f"{config.APP_NAME} · {r.period_label} ({r.start:%b %d, %Y} – {r.end:%b %d, %Y}) · generated "
               f"{r.generated_at:%Y-%m-%d %H:%M} · {config.MODES[r.mode]}", small),
             Spacer(1, 6), P(config.DISCLAIMER, small)]
    if r.mode == "demo":
        story.append(Paragraph(f"<b>{escape(config.DEMO_LABEL)}</b>", ParagraphStyle("demo", parent=small, textColor=colors.HexColor("#975A16"))))
    story += [P("Labels: " + " · ".join(LABELS.values()), small), P("Executive overview", h2)]
    story += [P(f"• {LABELS['calc']} {t}") for _, t in r.overview]
    if r.kpis:
        story.append(P("Primary KPIs", h2))
        data = [[P(h, ParagraphStyle("th2", parent=cell, textColor=colors.white)) for h in ("KPI", "Value", "Status", "Detail", "Sources")]]
        for x in r.kpis:
            data.append([P(x.name, cell), P(x.display, cell), P(x.status_label, cell), P(x.headline, cell), P(", ".join(x.sources), cell)])
        t = Table(data, colWidths=[1.5 * inch, 0.7 * inch, 1.0 * inch, 2.8 * inch, 1.1 * inch])
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), teal), ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#CBD5E0")),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story += [t, Spacer(1, 4)] + [P(f"{x.name}: {x.formula}", small) for x in r.kpis]
    if r.changes:
        story.append(P("What changed in the last 7 days", h2))
        story += [P(f"• {lbl}: {n}") for lbl, n in r.changes]
    sections = REPORT_TYPES[r.key][2]
    if "leaders" in sections:
        story += [P("Decisions required", h2)] + table(r.leaders, ["decision", "type", "due", "owner", "why"], [2.4, 1.1, 0.8, 1.2, 1.6])
    if "finance" in sections:
        story += [P("Financial exceptions", h2)] + table(r.finance, ["severity", "exception", "entity_id", "detail", "amount"], [0.7, 1.4, 1.1, 2.9, 0.9])
    if "recruitment" in sections:
        story += [P("Recruitment exceptions", h2)] + table(r.recruitment, ["severity", "exception", "entity_id", "detail", "owner"], [0.7, 1.5, 0.8, 3.0, 1.0])
    if not r.pipeline.empty:
        story += [P("Pipeline", h2)] + table(r.pipeline, ["candidate_id", "role", "stage", "next_action", "next_action_due"], [0.9, 1.6, 1.2, 2.2, 1.1])
    if "actions" in sections:
        story += [P("Outstanding action items", h2)] + table(r.actions, ["action_id", "title", "owner", "status", "due_date"], [0.7, 2.9, 1.3, 1.0, 1.0])
    if not r.decisions_log.empty:
        story += [P("Decision log", h2)] + table(r.decisions_log, ["title", "status", "due_date", "outcome"], [3.0, 0.8, 0.9, 2.3])
    story += [P("Recommended next actions", h2)] + [P(f"• {LABELS['rec']} {x}") for x in r.recommendations]
    story += [P("Data freshness and quality", h2)] + table(r.quality, ["dataset", "records", "completeness", "latest_update", "issues"], [1.8, 0.6, 0.9, 1.2, 2.5])
    story += [P("Data-quality limitations", h2)] + [P(f"• {x}", small) for x in r.limitations]
    story += [P("Source references", h2)] + table(r.sources, ["source_id", "category", "title", "location"], [0.7, 1.0, 3.6, 1.7], limit=60)

    def footer(canvas, _doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 7)
        canvas.setFillColor(colors.HexColor("#718096"))
        canvas.drawString(0.7 * inch, 0.45 * inch, f"{config.APP_NAME} — candidate-built proof of concept. Not an official company product.")
        canvas.drawRightString(letter[0] - 0.7 * inch, 0.45 * inch, f"Page {_doc.page}")
        canvas.restoreState()

    doc.build(story, onFirstPage=footer, onLaterPages=footer)
    return buf.getvalue()
