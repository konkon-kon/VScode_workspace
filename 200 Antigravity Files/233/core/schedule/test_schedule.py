"""Colocated unit tests for core.schedule (models, status, renewal roll, SQLite CRUD)."""

from datetime import date
from pathlib import Path

import pytest

from core.schedule import (
    ChecklistItem,
    HolidayCard,
    Milestone,
    PaperlessLink,
    ScheduleItem,
    ScheduleRepository,
    add_years_safe,
    compute_event_status,
    compute_next_cycle,
)


def test_event_status_detects_action_window_and_overdue() -> None:
    today = date(2027, 2, 10)
    in_window = compute_event_status("2027-03-31", notice_days=60, progress=50, reference_date=today)
    assert in_window.label == "Action Window"
    assert in_window.notice_start_date == "2027-01-30"

    overdue = compute_event_status("2027-02-01", notice_days=14, progress=20, reference_date=today)
    assert overdue.label == "Overdue"
    assert overdue.days_left == -9

    done = compute_event_status("2027-02-01", notice_days=14, progress=100, reference_date=today)
    assert done.label == "Completed"


def test_next_cycle_rolls_two_year_contract_and_handles_leap_day() -> None:
    rolled = compute_next_cycle(
        start_date_str="2025-04-01",
        end_date_str="2027-03-31",
        recurrence="Every 2 Years (Auto-roll)",
        milestones=[Milestone("2027-01-30", "60d Notice")],
    )
    assert rolled is not None
    new_start, new_end, new_milestones = rolled
    assert new_start == "2027-04-01"
    assert new_end == "2029-03-31"
    assert new_milestones[0].date == "2029-01-30"

    assert add_years_safe(date(2024, 2, 29), 1) == date(2025, 2, 28)

    passport = compute_next_cycle(
        start_date_str="2036-04-01",
        end_date_str="2036-04-01",
        recurrence="Every 10 Years",
        milestones=[],
    )
    assert passport == ("2046-04-01", "2046-04-01", [])


def test_repository_seeds_groups_and_persists_group_rename(tmp_path: Path) -> None:
    repo = ScheduleRepository(tmp_path / "schedule.db")
    assert repo.seed_sample_data_if_empty() is True
    assert repo.seed_sample_data_if_empty() is False

    groups = repo.list_groups()
    assert len(groups) == 3
    assert groups[0].name == "再生協議会"

    updated = repo.update_group("grp-2", name="JA Local Branch", visible=False, active_years=[2027, 2028])
    assert updated.name == "JA Local Branch"
    assert updated.visible is False
    assert updated.active_years == [2027, 2028]

    reloaded = {g.id: g for g in repo.list_groups()}
    assert reloaded["grp-2"].name == "JA Local Branch"


def test_repository_crud_and_mark_renewed_auto_roll(tmp_path: Path) -> None:
    repo = ScheduleRepository(tmp_path / "schedule.db")
    item = ScheduleItem(
        id="lease-test",
        title="Warehouse Lease",
        category="contract",
        start_date="2025-04-01",
        end_date="2027-03-31",
        notice_days=60,
        progress=90,
        recurrence="Every 2 Years (Auto-roll)",
        milestones=[Milestone("2027-01-30", "Notice Cutoff")],
        checklist=[ChecklistItem("Review lease", True)],
        paperless=PaperlessLink(142, "Rental Contract", ["233-sync", "cat:contract"]),
    )
    repo.create_item(item)

    rolled_item, history = repo.mark_renewed_and_roll(
        "lease-test", completed_date="2027-03-15", new_paperless_doc_id=305, note="Renewed 2Y"
    )
    assert rolled_item.start_date == "2027-04-01"
    assert rolled_item.end_date == "2029-03-31"
    assert rolled_item.progress == 0
    assert rolled_item.checklist[0].done is False
    assert rolled_item.paperless.doc_id == 305
    assert history.previous_end_date == "2027-03-31"
    assert history.next_end_date == "2029-03-31"
    assert len(repo.list_renewal_history()) == 1


def test_repository_creates_five_year_annual_series_and_validates_dates(tmp_path: Path) -> None:
    repo = ScheduleRepository(tmp_path / "schedule.db")
    base = ScheduleItem(
        id="",
        title="Soil Survey",
        category="submission",
        group_id="grp-1",
        start_date="2027-09-01",
        end_date="2027-10-15",
        notice_days=14,
        recurrence="Annual (5Y Plan-Ahead)",
        milestones=[Milestone("2027-10-15", "Submit")],
    )
    created = repo.create_annual_series(base)
    assert len(created) == 5
    assert [c.annual_year for c in created] == [2026, 2027, 2028, 2029, 2030]

    bad_item = ScheduleItem(
        id="bad",
        title="Invalid Dates",
        category="contract",
        start_date="2027-05-01",
        end_date="2027-04-01",
    )
    with pytest.raises(ValueError, match="cannot be earlier than start date"):
        repo.create_item(bad_item)

    card = repo.create_card(HolidayCard("", "birthday", "Mom", "2027-02-14", "2027-02-14", "🎂"))
    assert repo.delete_card(card.id) is True


def test_add_plan_years_extends_existing_annual_series_beyond_2030(tmp_path: Path) -> None:
    repo = ScheduleRepository(tmp_path / "schedule.db")
    repo.seed_sample_data_if_empty()

    # Starter items default to zero milestones & zero checklist steps
    base_2030 = repo.get_item("g1-farm-plan-2030")
    assert base_2030 is not None
    assert base_2030.milestones == []
    assert base_2030.checklist == []

    # Optional user-added milestones still roll forward cleanly into new years
    base_2030.milestones = [Milestone("2030-03-10", "Draft Review '30")]
    repo.update_item(base_2030)

    result = repo.add_plan_years([2031, 2032])
    assert result["planYears"] == [2026, 2027, 2028, 2029, 2030, 2031, 2032]
    assert result["addedYears"] == [2031, 2032]
    # 11 starter annual series (7 for 再生協議会 + 2 + 2) x 2 added years = 22 newly created annual items
    assert result["createdItemsCount"] == 22

    extended_item = repo.get_item("g1-farm-plan-2031")
    assert extended_item is not None
    assert extended_item.end_date == "2031-03-31"
    assert extended_item.milestones[0].label == "Draft Review '31"

    # Re-adding an existing year is idempotent (creates 0 duplicates)
    repeat = repo.add_plan_years([2031])
    assert repeat["addedYears"] == []
    assert repeat["createdItemsCount"] == 0

    # Display start year persists cleanly for the 5-year main window
    assert repo.set_display_start_year(2028) == 2028
    assert repo.get_display_start_year() == 2028


def test_update_annual_series_renames_all_years_in_row(tmp_path: Path) -> None:
    repo = ScheduleRepository(tmp_path / "schedule.db")
    repo.seed_sample_data_if_empty()

    item_2027 = repo.get_item("g1-farm-plan-2027")
    assert item_2027 is not None
    item_2027.title = "営農計画書 (2027)"
    item_2027.notice_days = 30

    updated = repo.update_annual_series(item_2027)
    assert len(updated) == 5

    reloaded_2026 = repo.get_item("g1-farm-plan-2026")
    reloaded_2027 = repo.get_item("g1-farm-plan-2027")
    assert reloaded_2026 is not None and reloaded_2027 is not None
    assert reloaded_2026.series_title == "営農計画書"
    assert reloaded_2026.title == "営農計画書 (2026)"
    assert reloaded_2027.title == "営農計画書 (2027)"
    assert reloaded_2026.notice_days == 30


def test_import_full_snapshot_restores_data_and_saves_safety_backup(tmp_path: Path) -> None:
    repo = ScheduleRepository(tmp_path / "schedule.db")
    repo.seed_sample_data_if_empty()
    repo.add_plan_years([2031])
    repo.update_group("grp-1", name="Custom Saisei")
    snapshot = repo.export_full_snapshot()

    # Mutate database, then restore from JSON snapshot
    repo.update_group("grp-1", name="Wiped Name")
    repo.delete_item("rent-1")
    assert repo.get_item("rent-1") is None

    summary = repo.import_full_snapshot(snapshot)
    assert summary["groups"] == 3
    assert summary["items"] == len(snapshot["items"])
    assert (tmp_path / summary["safetyBackupFile"]).is_file()
    assert repo.get_item("rent-1") is not None
    assert repo.list_groups()[0].name == "Custom Saisei"
    assert 2031 in repo.get_plan_years()

    # Corrupted snapshot must fail validation without deleting existing data
    with pytest.raises(ValueError, match="expected 'groups' and 'items'"):
        repo.import_full_snapshot({"bad": True})
    assert repo.get_item("rent-1") is not None
