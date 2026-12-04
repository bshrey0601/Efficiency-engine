"""Meeting-note extraction: unstructured notes -> PROPOSED action items and decisions.

Rule-based (no external AI). Every extracted item is a proposal: it is shown in
an editable review grid and is saved only after a person approves it.
"""
from __future__ import annotations

import re
from datetime import date, timedelta

import pandas as pd

WEEKDAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
ACTION_MARK = re.compile(r"^(?:action(?: item)?|ai|todo|to do|task|follow[- ]?up|next step)\s*[:\-–]\s*(.+)$", re.I)
DECISION_MARK = re.compile(r"^(?:decision|decided|agreed|approved)\s*[:\-–]\s*(.+)$", re.I)
CHECKBOX = re.compile(r"^\[\s?\]\s*(.+)$")
OWNER_AT = re.compile(r"@([A-Za-z][\w.\-]*(?:\s[A-Z][a-z]+)?)")
OWNER_FIELD = re.compile(r"\b(?:owner|assigned to|assignee)\s*[:=]\s*([A-Za-z][\w .\-]{1,40}?)(?=[,;)]|$|\s+(?:by|due)\b)", re.I)
WILL = re.compile(r"^([A-Z][a-z]+(?:\s[A-Z][a-z]+)?)\s+(?:will|to)\s+(.+)$")
ISO = re.compile(r"\b(20\d{2}-\d{2}-\d{2})\b")
MDY = re.compile(r"\b(\d{1,2})/(\d{1,2})(?:/(\d{2,4}))?\b")
BY_DAY = re.compile(r"\b(?:by|due|on|before)\s+(?:next\s+)?(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b", re.I)


def _next_weekday(as_of: date, idx: int) -> date:
    delta = (idx - as_of.weekday()) % 7
    return as_of + timedelta(days=delta or 7)


def parse_due(text: str, as_of: date) -> date | None:
    t = text.lower()
    m = ISO.search(t)
    if m:
        try:
            return date.fromisoformat(m.group(1))
        except ValueError:
            return None
    m = MDY.search(t)
    if m:
        month, day = int(m.group(1)), int(m.group(2))
        year = int(m.group(3)) if m.group(3) else as_of.year
        year = year + 2000 if year < 100 else year
        try:
            d = date(year, month, day)
            return d if m.group(3) or d >= as_of - timedelta(days=30) else date(year + 1, month, day)
        except ValueError:
            return None
    if re.search(r"\b(eod|end of day|today)\b", t):
        return as_of
    if "tomorrow" in t:
        return as_of + timedelta(days=1)
    if re.search(r"end of (the )?week|\beow\b", t):
        return _next_weekday(as_of, 4) if as_of.weekday() > 4 else as_of + timedelta(days=4 - as_of.weekday())
    if "next week" in t:
        return as_of + timedelta(days=7)
    if re.search(r"end of (the )?month|\beom\b", t):
        nxt = (as_of.replace(day=28) + timedelta(days=4))
        return nxt - timedelta(days=nxt.day)
    m = BY_DAY.search(t)
    if m:
        idx = [w[:3] for w in WEEKDAYS].index(m.group(1)[:3].lower())
        return _next_weekday(as_of, idx)
    return None


def _clean(text: str) -> str:
    text = OWNER_AT.sub("", text)
    text = OWNER_FIELD.sub("", text)
    text = re.sub(r"\(\s*\)", "", text)
    text = re.sub(r"\bnext week\b", "", text, flags=re.I)
    text = re.sub(r"^\s*(to|will)\s+", "", text, flags=re.I)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip(" -–;,.")


def extract(notes: str, as_of: date) -> tuple[pd.DataFrame, list[str]]:
    actions, decisions = [], []
    for raw in (notes or "").splitlines():
        line = re.sub(r"^\s*(?:[-*•]|\d+[.)])\s*", "", raw).strip()
        if not line:
            continue
        d = DECISION_MARK.match(line)
        if d:
            decisions.append(d.group(1).strip())
            continue
        body, confidence, owner = None, "Medium", None
        m = ACTION_MARK.match(line) or CHECKBOX.match(line)
        if m:
            body, confidence = m.group(1), "High"
        elif OWNER_AT.search(line):
            body = line
        else:
            w = WILL.match(line)
            if w and w.group(1).lower() not in ("we", "they", "it", "this", "there"):
                owner, body = w.group(1), w.group(2)
        if body is None:
            continue
        if owner is None:
            om = OWNER_AT.search(body) or OWNER_FIELD.search(body)
            owner = om.group(1).replace(".", " ").strip().title() if om else None
            if owner is None:
                w = WILL.match(body)
                if w:
                    owner, body = w.group(1), w.group(2)
        low = body.lower()
        priority = "High" if re.search(r"urgent|asap|critical|high priority|!!", low) else (
            "Low" if re.search(r"low priority|nice to have|when possible", low) else "Medium")
        blocked = re.search(r"\bblocked\b|waiting on|waiting for", low)
        title = _clean(re.sub(r"\b(by|due|before)\s+(next\s+)?(mon|tue|wed|thu|fri|sat|sun)[a-z]*\b|\b(by|due)\s+20\d{2}-\d{2}-\d{2}\b|\b(by|due)\s+\d{1,2}/\d{1,2}(/\d{2,4})?\b|\bby (eod|tomorrow|end of (the )?(week|month)|next week)\b|\(?(urgent|asap|high priority|low priority)\)?",
                                 "", body, flags=re.I))
        if len(title) < 4:
            continue
        actions.append(dict(
            approve=True, title=title[0].upper() + title[1:], owner=owner, due_date=parse_due(body, as_of),
            priority=priority, status="Blocked" if blocked else "Not Started",
            blocker=body if blocked else None,
            requires_leadership=bool(re.search(r"escalat|director|leadership", low)),
            confidence=confidence, source_text=raw.strip(),
        ))
    cols = ["approve", "title", "owner", "due_date", "priority", "status", "blocker", "requires_leadership", "confidence", "source_text"]
    return pd.DataFrame(actions, columns=cols), decisions


SAMPLE_NOTES = """Weekly operations sync — notes
- Decision: pilot standardized intake for vendor setup, billing and access requests
- Action: @Priya to publish the vendor setup checklist by Friday
- Marcus will confirm owners for the billing status queue by 2026-12-10
- TODO: migrate candidate tracker into the recruitment module (owner: Talent Partner A) next week
- Follow-up: escalate SharePoint permission review to the Director — blocked waiting on IT security (urgent)
- [ ] Draft Teams channel guidelines for asynchronous updates
- General discussion about the holiday schedule (no action)"""
