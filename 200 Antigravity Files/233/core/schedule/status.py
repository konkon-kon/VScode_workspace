"""Pure date calculations for countdown status, notice windows, and renewal auto-roll."""

from __future__ import annotations

import calendar
from datetime import date, timedelta

from core.schedule.models import EventStatus, Milestone, parse_iso_date


def add_months_safe(source: date, months: int) -> date:
    """Advance a date by N months, clamping day-of-month safely (e.g., Feb 29 -> Feb 28)."""
    zero_based_month = (source.month - 1) + months
    target_year = source.year + (zero_based_month // 12)
    target_month = (zero_based_month % 12) + 1
    max_day = calendar.monthrange(target_year, target_month)[1]
    return date(target_year, target_month, min(source.day, max_day))


def add_years_safe(source: date, years: int) -> date:
    """Advance a date by N years, handling leap-day Feb 29 safely."""
    return add_months_safe(source, years * 12)


def compute_notice_start_date(end_date_str: str, notice_days: int) -> str | None:
    """Return the ISO date when the advance Notice/Action Window opens, or None."""
    if notice_days <= 0:
        return None
    end_date = parse_iso_date(end_date_str, "end_date")
    return (end_date - timedelta(days=notice_days)).isoformat()


def compute_event_status(
    end_date_str: str,
    notice_days: int,
    progress: int,
    reference_date: date | None = None,
) -> EventStatus:
    """Determine traffic-light urgency status for a schedule item."""
    today = reference_date or date.today()
    end_date = parse_iso_date(end_date_str, "end_date")
    days_left = (end_date - today).days
    notice_start_str = compute_notice_start_date(end_date_str, notice_days)

    if progress >= 100:
        return EventStatus("Completed", "var(--success)", days_left, notice_start_str)
    if days_left < 0:
        return EventStatus("Overdue", "var(--error)", days_left, notice_start_str)
    if notice_start_str is not None and today >= parse_iso_date(notice_start_str):
        return EventStatus("Action Window", "var(--warning)", days_left, notice_start_str)
    if days_left <= 90:
        return EventStatus("Prepare Soon", "var(--chart-5)", days_left, notice_start_str)
    return EventStatus("On Track", "var(--success)", days_left, notice_start_str)


def months_for_recurrence(recurrence: str) -> int:
    """Map a human-readable recurrence label to the number of months to roll forward."""
    normalized = (recurrence or "").lower()
    if "monthly" in normalized:
        return 1
    if "every 10 years" in normalized or "10-year" in normalized:
        return 120
    if "every 5 years" in normalized or "5-year" in normalized:
        return 60
    if "every 3 years" in normalized or "3-year" in normalized:
        return 36
    if "every 2 years" in normalized or "2-year" in normalized:
        return 24
    if "annual" in normalized or "every 1 year" in normalized:
        return 12
    return 0


def compute_next_cycle(
    start_date_str: str,
    end_date_str: str,
    recurrence: str,
    milestones: list[Milestone],
) -> tuple[str, str, list[Milestone]] | None:
    """Shift start, end, and milestones forward by one recurrence cycle.

    Returns None when the item is one-time / non-recurring.
    """
    months = months_for_recurrence(recurrence)
    if months <= 0:
        return None

    old_start = parse_iso_date(start_date_str, "start_date")
    old_end = parse_iso_date(end_date_str, "end_date")
    new_start = add_months_safe(old_start, months)
    new_end = add_months_safe(old_end, months)

    rolled_milestones: list[Milestone] = []
    for milestone in milestones:
        old_ms_date = parse_iso_date(milestone.date, "milestone.date")
        new_ms_date = add_months_safe(old_ms_date, months)
        rolled_milestones.append(Milestone(date=new_ms_date.isoformat(), label=milestone.label))

    return new_start.isoformat(), new_end.isoformat(), rolled_milestones
