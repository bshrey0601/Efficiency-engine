"""Acceptance criterion 20: sensitive information is excluded from the public repository.

The candidate names from the case study are checked by SHA-256 so this test does not itself
contain them.
"""
from __future__ import annotations

import hashlib
import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TEXT_SUFFIXES = {".py", ".md", ".csv", ".toml", ".yml", ".yaml", ".txt", ".sql", ".css", ".svg", ".example", ".json", ".html"}
SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "private", ".venv", "venv"}


def _sha(word: str) -> str:
    return hashlib.sha256(word.lower().encode()).hexdigest()


# SHA-256 of the lower-cased first names given in the case study (case-insensitive check).
NAME_HASHES = {
    "bb44bf07cf9a2db0554bba63a03d822c927deae77df101874496df5a6a3e896d",
    "9e02d06dd535a7663c0eb74ffe3c634122a35fb93707b31702cc33a5ef0b7b31",
}
# SHA-256 of the two-letter initials given in the case study. Checked case-sensitively in prose/data files
# only, because the lower-case module alias for the report generator legitimately uses the same letters.
INITIALS_HASH = "fdb420b73cbe242bfcf946b4a5e095d711c891ed78e12a724b9878166a4068c8"
PROSE_SUFFIXES = {".md", ".csv", ".txt", ".json", ".html"}


def _files():
    for p in ROOT.rglob("*"):
        if p.is_file() and not (set(p.relative_to(ROOT).parts) & SKIP_DIRS):
            yield p


def _ignored(path: Path) -> bool:
    r = subprocess.run(["git", "check-ignore", "-q", str(path)], cwd=ROOT, capture_output=True)
    return r.returncode == 0


def test_no_case_study_pdf_or_databases_or_secrets_are_tracked():
    for p in _files():
        rel = p.relative_to(ROOT).as_posix()
        if p.suffix.lower() == ".pdf" or p.suffix in {".db", ".sqlite", ".sqlite3"} or p.name in {"secrets.toml", ".env"}:
            assert _ignored(p), f"{rel} must not be committed"


def test_gitignore_covers_sensitive_paths():
    gi = (ROOT / ".gitignore").read_text()
    for pattern in ("*.pdf", "*.db", ".streamlit/secrets.toml", ".env", "private/"):
        assert pattern in gi


def test_candidate_names_from_case_study_are_not_in_repository():
    for p in _files():
        if p.suffix not in TEXT_SUFFIXES and p.name != ".gitignore":
            continue
        words = set(re.findall(r"[A-Za-z]{2,}", p.read_text(errors="ignore")))
        leaked = {w for w in words if _sha(w) in NAME_HASHES}
        if p.suffix in PROSE_SUFFIXES:
            leaked |= {w for w in words if hashlib.sha256(w.encode()).hexdigest() == INITIALS_HASH}
        assert not leaked, f"{p.relative_to(ROOT)} contains a case-study candidate name"


def test_no_credentials_in_source():
    pattern = re.compile(r"(api[_-]?key|secret|password|token)\s*=\s*['\"][^'\"\s]{8,}['\"]", re.I)
    for p in _files():
        if p.suffix == ".py" or p.suffix == ".toml" or p.name.endswith(".example"):
            text = p.read_text(errors="ignore")
            assert not pattern.search(text), f"possible credential in {p.relative_to(ROOT)}"
