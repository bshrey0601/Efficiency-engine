"""Shared fixtures: every test gets fresh, isolated SQLite databases and a pinned business date."""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
AS_OF = "2026-12-04"
os.environ["EE_AS_OF"] = AS_OF  # deterministic dates for seeding and rules

from database.connection import dispose_all, get_engine, init_db  # noqa: E402
from database.seed_demo_data import seed  # noqa: E402
from services.authentication import Actor  # noqa: E402


def _make(tmp_path: Path, mode: str):
    url = f"sqlite:///{(tmp_path / f'{mode}.db').as_posix()}"
    engine = get_engine(mode, url)
    init_db(engine)
    seed(engine, mode)
    return engine


@pytest.fixture
def demo(tmp_path):
    engine = _make(tmp_path, "demo")
    yield engine
    dispose_all()


@pytest.fixture
def factual(tmp_path):
    engine = _make(tmp_path, "factual")
    yield engine
    dispose_all()


@pytest.fixture
def director():
    return Actor("Director (test)", "Director of Operations")


@pytest.fixture
def finance_user():
    return Actor("Finance (test)", "Finance Analyst")


@pytest.fixture
def recruiter():
    return Actor("Recruiter (test)", "Recruitment Specialist")


@pytest.fixture
def coordinator():
    return Actor("Coordinator (test)", "Operations Coordinator")


@pytest.fixture
def employee():
    return Actor("Employee (test)", "Employee")


@pytest.fixture
def as_of():
    from datetime import date

    return date.fromisoformat(AS_OF)
