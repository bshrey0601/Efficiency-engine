"""Registry of st.Page objects so pages can link to each other (set by app.py each run)."""
from __future__ import annotations

import streamlit as st

PAGES: dict = {}


def link(key: str, label: str, icon: str | None = None) -> None:
    page = PAGES.get(key)
    if page is not None:
        st.page_link(page, label=label, icon=icon)
