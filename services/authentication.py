"""Role-based access control.

In the local demonstration, the role is chosen from a sidebar selector — this is
*simulated role switching*, not authentication. For production, replace
``current_actor`` in the UI shell with the identity supplied by company SSO
(e.g. Microsoft Entra ID through Streamlit's OIDC support or a reverse proxy)
and keep the same scope checks, which are enforced in the data-access layer
(``database/queries.py``) as well as in the pages.
"""
from __future__ import annotations

from dataclasses import dataclass

SCOPES = {
    "executive": "Executive Command Center and cross-module KPIs",
    "finance.read": "View financial records",
    "finance.write": "Add or edit financial records",
    "recruitment.read": "View requisitions and candidates",
    "recruitment.write": "Edit requisitions, candidates and stages",
    "meetings.read": "View meetings, action items and decisions",
    "meetings.write": "Create meetings, tasks and decisions",
    "admin.self_service": "Knowledge center and own requests",
    "admin.queue": "Work the administrative request queue",
    "intake": "Unified Data Intake Center",
    "assistant": "Operations assistant",
    "reports": "Executive reporting and exports",
    "automation.run": "Run automations and manage the outbox",
    "audit": "Data sources and audit trail",
    "settings": "Settings and administration",
    "decisions.manage": "Acknowledge, assign, defer or resolve leadership items",
    "meetings.self_update": "Submit asynchronous updates on one's own action items",
}

ROLE_SCOPES: dict[str, set[str]] = {
    "Director of Operations": set(SCOPES) - {"settings"},
    "Finance Analyst": {"executive", "finance.read", "finance.write", "meetings.read", "admin.self_service",
                        "intake", "assistant", "reports", "audit", "meetings.self_update"},
    "Recruitment Specialist": {"recruitment.read", "recruitment.write", "meetings.read", "admin.self_service",
                               "intake", "assistant", "meetings.self_update"},
    "Operations Coordinator": {"executive", "meetings.read", "meetings.write", "admin.self_service", "admin.queue",
                               "intake", "assistant", "reports", "automation.run", "audit", "meetings.self_update"},
    "Employee": {"admin.self_service", "assistant", "meetings.self_update"},
    "Administrator": set(SCOPES),
}
ROLE_NAMES = list(ROLE_SCOPES)

# Which scope a page requires.
PAGE_SCOPES = {
    "briefing": "executive",
    "decisions": "executive",
    "my_updates": "meetings.self_update",
    "impact": "reports",
    "executive": "executive",
    "finance": "finance.read",
    "recruitment": "recruitment.read",
    "meetings": "meetings.read",
    "self_service": "admin.self_service",
    "intake": "intake",
    "assistant": "assistant",
    "reporting": "reports",
    "automation": "automation.run",
    "audit": "audit",
    "settings": "settings",
    "about": None,
}

# Intake entities require the write scope of their module.
ENTITY_WRITE_SCOPE = {
    "financial_transactions": "finance.write",
    "vendors": "finance.write",
    "recruitment_requisitions": "recruitment.write",
    "candidate_applications": "recruitment.write",
    "action_items": "meetings.write",
    "meetings": "meetings.write",
    "administrative_requests": "admin.self_service",
}


class AccessDenied(PermissionError):
    """Raised when an actor lacks the scope required for an operation."""


@dataclass(frozen=True)
class Actor:
    name: str
    role: str

    @property
    def scopes(self) -> set[str]:
        return ROLE_SCOPES.get(self.role, set())


def can(actor: Actor | None, scope: str | None) -> bool:
    if scope is None:
        return True
    return actor is not None and scope in actor.scopes


def require(actor: Actor | None, scope: str) -> None:
    if not can(actor, scope):
        role = actor.role if actor else "anonymous"
        raise AccessDenied(f"Role '{role}' is not permitted to access '{SCOPES.get(scope, scope)}'.")


SYSTEM = Actor("automation-runner", "Administrator")
