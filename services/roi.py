"""Business-impact projections. These are PROJECTIONS from adjustable assumptions, not results.

Baselines are case-study facts: 10 Director hours/week (CS-01) and 5 status
meetings/week (CS-04). Time recovered is capacity, not guaranteed cash savings.

Double counting is avoided: if the Director's 10 weekly hours already include
the time spent in status meetings (the default, conservative reading), the
Director's own seat in each replaced meeting is removed from the meeting
savings so the same hour is never counted twice.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass

BASELINE_DIRECTOR_HOURS = 10
BASELINE_STATUS_MEETINGS = 5


@dataclass
class ROIInputs:
    status_check_reduction_pct: float = 50.0
    meetings_replaced: int = 3
    meeting_minutes: int = 45
    attendees: int = 6
    director_hours_include_meetings: bool = True
    working_weeks: int = 46
    director_hourly_cost: float = 110.0
    team_hourly_cost: float = 55.0
    software_annual: float = 3000.0
    implementation_cost: float = 12000.0
    maintenance_annual: float = 4000.0


SCENARIOS = {
    "Conservative": ROIInputs(30, 2, 30, 5, True, 46, 110, 55, 3000, 15000, 5000),
    "Moderate": ROIInputs(50, 3, 45, 6, True, 46, 110, 55, 3000, 12000, 4000),
    "Optimistic": ROIInputs(70, 4, 45, 7, True, 46, 110, 55, 3000, 10000, 3000),
}


def calculate(i: ROIInputs) -> dict:
    if not 0 <= i.status_check_reduction_pct <= 100:
        raise ValueError("Reduction must be between 0 and 100%")
    if not 0 <= i.meetings_replaced <= BASELINE_STATUS_MEETINGS:
        raise ValueError(f"Meetings replaced must be between 0 and {BASELINE_STATUS_MEETINGS}")
    if i.attendees < 1 or i.meeting_minutes < 0 or i.working_weeks < 1:
        raise ValueError("Attendees, minutes and weeks must be positive")
    director_week = BASELINE_DIRECTOR_HOURS * i.status_check_reduction_pct / 100
    meeting_hours_each = i.meeting_minutes / 60
    gross_meeting_week = i.meetings_replaced * meeting_hours_each * i.attendees
    overlap_week = i.meetings_replaced * meeting_hours_each if i.director_hours_include_meetings else 0.0
    team_week = gross_meeting_week - overlap_week
    total_week = director_week + team_week
    annual_hours = total_week * i.working_weeks
    value = (director_week * i.director_hourly_cost + team_week * i.team_hourly_cost) * i.working_weeks
    annual_costs = i.software_annual + i.maintenance_annual
    first_year_cost = i.implementation_cost + annual_costs
    net_first_year = value - first_year_cost
    roi = net_first_year / first_year_cost * 100 if first_year_cost > 0 else None
    monthly_net = (value - annual_costs) / 12
    payback = i.implementation_cost / monthly_net if monthly_net > 0 else None
    return {
        "inputs": asdict(i),
        "director_hours_week": director_week,
        "meeting_hours_week_gross": gross_meeting_week,
        "overlap_removed_week": overlap_week,
        "team_hours_week": team_week,
        "total_hours_week": total_week,
        "annual_hours": annual_hours,
        "capacity_value": value,
        "annual_running_costs": annual_costs,
        "first_year_cost": first_year_cost,
        "net_first_year": net_first_year,
        "roi_first_year_pct": roi,
        "payback_months": payback,
    }
