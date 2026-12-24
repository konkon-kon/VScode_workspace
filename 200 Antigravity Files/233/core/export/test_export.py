"""Colocated unit tests for core.export (.ics calendar generation)."""

from core.export import export_items_to_ics
from core.schedule import ChecklistItem, HolidayCard, ScheduleItem


def test_export_items_to_ics_includes_deadline_notice_and_cards() -> None:
    item = ScheduleItem(
        id="rent-1",
        title="Building Lease, Main",
        category="contract",
        start_date="2025-04-01",
        end_date="2027-03-31",
        notice_days=60,
        checklist=[ChecklistItem("Notify landlord", False)],
        notes="Renew or cancel 60 days prior.",
    )
    card = HolidayCard("c1", "holiday", "Golden Week", "2027-04-29", "2027-05-05", "🎏", "Offices closed")

    ics_text = export_items_to_ics([item], cards=[card])

    assert ics_text.startswith("BEGIN:VCALENDAR\r\n")
    assert "END:VCALENDAR\r\n" in ics_text
    assert "SUMMARY:[DUE] Building Lease\\, Main" in ics_text
    assert "DTSTART;VALUE=DATE:20270331" in ics_text
    assert "DTEND;VALUE=DATE:20270401" in ics_text
    assert "SUMMARY:[Notice 60d] Building Lease\\, Main" in ics_text
    assert "DTSTART;VALUE=DATE:20270130" in ics_text
    assert "SUMMARY:🎏 Golden Week" in ics_text
    assert "DTEND;VALUE=DATE:20270506" in ics_text
