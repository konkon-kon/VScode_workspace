"""SQLite storage repository for Project 233 (with Day-1 Paperless-ngx fields)."""

from __future__ import annotations

import json
import sqlite3
import uuid
from datetime import date, datetime
from pathlib import Path
from typing import Any

from core.schedule.models import (
    AnnualGroup,
    ChecklistItem,
    HolidayCard,
    Milestone,
    PaperlessLink,
    RenewalHistoryEntry,
    ScheduleItem,
)
from core.schedule.status import compute_next_cycle

DEFAULT_PLAN_YEARS = [2026, 2027, 2028, 2029, 2030]


def _utc_now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _safe_year_md(year: int, month_day: str) -> str:
    """Combine YYYY + MM-DD safely, clamping Feb 29 to Feb 28 on non-leap years."""
    if month_day == "02-29":
        try:
            date(year, 2, 29)
        except ValueError:
            return f"{year}-02-28"
    return f"{year}-{month_day}"


class ScheduleRepository:
    """Explicit, boring SQLite repository for schedules, annual groups, and holiday cards."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_schema()

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.db_path)
        connection.row_factory = sqlite3.Row
        return connection

    def initialize_schema(self) -> None:
        """Create tables if they do not exist yet."""
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS annual_groups (
                    id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    tag_slug TEXT NOT NULL,
                    color_token TEXT NOT NULL,
                    visible INTEGER NOT NULL DEFAULT 1,
                    active_years_json TEXT NOT NULL,
                    sort_order INTEGER NOT NULL DEFAULT 0
                );

                CREATE TABLE IF NOT EXISTS schedule_items (
                    id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    category TEXT NOT NULL,
                    group_id TEXT,
                    series_key TEXT,
                    series_title TEXT,
                    annual_year INTEGER,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    notice_days INTEGER NOT NULL DEFAULT 30,
                    progress INTEGER NOT NULL DEFAULT 0,
                    recurrence TEXT NOT NULL DEFAULT 'One-Time (Temporary)',
                    milestones_json TEXT NOT NULL DEFAULT '[]',
                    checklist_json TEXT NOT NULL DEFAULT '[]',
                    notes TEXT NOT NULL DEFAULT '',
                    paperless_doc_id INTEGER,
                    paperless_doc_type TEXT NOT NULL DEFAULT '',
                    paperless_tags_json TEXT NOT NULL DEFAULT '[]',
                    paperless_url TEXT NOT NULL DEFAULT '',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS holiday_cards (
                    id TEXT PRIMARY KEY,
                    card_type TEXT NOT NULL,
                    title TEXT NOT NULL,
                    start_date TEXT NOT NULL,
                    end_date TEXT NOT NULL,
                    icon TEXT NOT NULL DEFAULT '🗓️',
                    note TEXT NOT NULL DEFAULT ''
                );

                CREATE TABLE IF NOT EXISTS renewal_history (
                    id TEXT PRIMARY KEY,
                    item_id TEXT NOT NULL,
                    item_title TEXT NOT NULL,
                    completed_date TEXT NOT NULL,
                    previous_end_date TEXT NOT NULL,
                    next_end_date TEXT NOT NULL,
                    notes TEXT NOT NULL DEFAULT '',
                    paperless_doc_id INTEGER
                );

                CREATE TABLE IF NOT EXISTS app_settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );
                """
            )

    def seed_sample_data_if_empty(self) -> bool:
        """Populate starter groups, 再生協議会 5-year series, contracts, and holidays on first run."""
        with self._connect() as conn:
            group_count = conn.execute("SELECT COUNT(*) FROM annual_groups").fetchone()[0]
            item_count = conn.execute("SELECT COUNT(*) FROM schedule_items").fetchone()[0]
            if group_count > 0 or item_count > 0:
                return False

        starter_groups = [
            AnnualGroup("grp-1", "再生協議会", "grp:saisei", "var(--chart-6)", True, list(DEFAULT_PLAN_YEARS), 1),
            AnnualGroup("grp-2", "City Hall / JA Docs", "grp:municipal", "var(--chart-5)", True, [2026, 2027, 2028], 2),
            AnnualGroup("grp-3", "Tax & Labor Filings", "grp:tax-labor", "var(--chart-3)", False, list(DEFAULT_PLAN_YEARS), 3),
        ]
        for group in starter_groups:
            self._insert_group(group)

        for item in _build_starter_items():
            self.create_item(item)

        for card in _build_starter_cards():
            self.create_card(card)

        return True

    # --- Annual Groups ---

    def _insert_group(self, group: AnnualGroup) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT OR REPLACE INTO annual_groups
                (id, name, tag_slug, color_token, visible, active_years_json, sort_order)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    group.id,
                    group.name,
                    group.tag_slug,
                    group.color_token,
                    1 if group.visible else 0,
                    json.dumps(sorted(set(group.active_years))),
                    group.sort_order,
                ),
            )

    def list_groups(self) -> list[AnnualGroup]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM annual_groups ORDER BY sort_order ASC, id ASC"
            ).fetchall()
        return [
            AnnualGroup(
                id=row["id"],
                name=row["name"],
                tag_slug=row["tag_slug"],
                color_token=row["color_token"],
                visible=bool(row["visible"]),
                active_years=[int(y) for y in json.loads(row["active_years_json"])],
                sort_order=int(row["sort_order"]),
            )
            for row in rows
        ]

    def update_group(
        self,
        group_id: str,
        name: str | None = None,
        visible: bool | None = None,
        active_years: list[int] | None = None,
    ) -> AnnualGroup:
        groups = {g.id: g for g in self.list_groups()}
        if group_id not in groups:
            raise KeyError(f"Annual doc group '{group_id}' was not found.")
        group = groups[group_id]

        if name is not None:
            cleaned = name.strip()
            if not cleaned:
                raise ValueError("Annual doc group name cannot be empty.")
            group.name = cleaned
        if visible is not None:
            group.visible = bool(visible)
        if active_years is not None:
            group.active_years = sorted({int(year) for year in active_years})

        self._insert_group(group)
        return group

    # --- Schedule Items ---

    def _row_to_item(self, row: sqlite3.Row) -> ScheduleItem:
        milestones = [Milestone.from_dict(m) for m in json.loads(row["milestones_json"])]
        checklist = [ChecklistItem.from_dict(c) for c in json.loads(row["checklist_json"])]
        tags = [str(t) for t in json.loads(row["paperless_tags_json"])]
        return ScheduleItem(
            id=row["id"],
            title=row["title"],
            category=row["category"],
            group_id=row["group_id"],
            series_key=row["series_key"],
            series_title=row["series_title"],
            annual_year=row["annual_year"],
            start_date=row["start_date"],
            end_date=row["end_date"],
            notice_days=int(row["notice_days"]),
            progress=int(row["progress"]),
            recurrence=row["recurrence"],
            milestones=milestones,
            checklist=checklist,
            notes=row["notes"],
            paperless=PaperlessLink(
                doc_id=row["paperless_doc_id"],
                doc_type=row["paperless_doc_type"],
                tags=tags,
                url=row["paperless_url"],
            ),
        )

    def list_items(self) -> list[ScheduleItem]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM schedule_items ORDER BY end_date ASC, title ASC"
            ).fetchall()
        return [self._row_to_item(row) for row in rows]

    def get_item(self, item_id: str) -> ScheduleItem | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM schedule_items WHERE id = ?", (item_id,)
            ).fetchone()
        return self._row_to_item(row) if row else None

    def create_item(self, item: ScheduleItem) -> ScheduleItem:
        item.validate()
        if not item.id:
            item.id = f"ev-{uuid.uuid4().hex[:10]}"
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO schedule_items (
                    id, title, category, group_id, series_key, series_title, annual_year,
                    start_date, end_date, notice_days, progress, recurrence,
                    milestones_json, checklist_json, notes,
                    paperless_doc_id, paperless_doc_type, paperless_tags_json, paperless_url,
                    created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    item.id,
                    item.title,
                    item.category,
                    item.group_id,
                    item.series_key,
                    item.series_title,
                    item.annual_year,
                    item.start_date,
                    item.end_date,
                    item.notice_days,
                    item.progress,
                    item.recurrence,
                    json.dumps([m.to_dict() for m in item.milestones], ensure_ascii=False),
                    json.dumps([c.to_dict() for c in item.checklist], ensure_ascii=False),
                    item.notes,
                    item.paperless.doc_id,
                    item.paperless.doc_type,
                    json.dumps(item.paperless.tags, ensure_ascii=False),
                    item.paperless.url,
                    now,
                    now,
                ),
            )
        return item

    def create_annual_series(
        self,
        base_item: ScheduleItem,
        years: list[int] | None = None,
    ) -> list[ScheduleItem]:
        """Create a grouped multi-year annual submission series across all configured plan years."""
        base_item.validate()
        target_years = years or self.get_plan_years()
        series_key = base_item.series_key or f"series-{uuid.uuid4().hex[:8]}"
        start_md = base_item.start_date[5:]
        end_md = base_item.end_date[5:]

        created: list[ScheduleItem] = []
        for year in target_years:
            milestones = [
                Milestone(date=_safe_year_md(year, m.date[5:]), label=f"{m.label} '{str(year)[2:]}")
                for m in base_item.milestones
            ]
            year_item = ScheduleItem(
                id=f"{series_key}-{year}",
                title=f"{base_item.title} ({year})",
                category=base_item.category,
                group_id=base_item.group_id,
                series_key=series_key,
                series_title=base_item.title,
                annual_year=year,
                start_date=_safe_year_md(year, start_md),
                end_date=_safe_year_md(year, end_md),
                notice_days=base_item.notice_days,
                progress=base_item.progress,
                recurrence=base_item.recurrence,
                milestones=milestones,
                checklist=[ChecklistItem(text=c.text, done=c.done) for c in base_item.checklist],
                notes=base_item.notes,
                paperless=PaperlessLink(
                    doc_id=None,
                    doc_type=base_item.paperless.doc_type,
                    tags=list(base_item.paperless.tags),
                    url=base_item.paperless.url,
                ),
            )
            created.append(self.create_item(year_item))
        return created

    def update_item(self, item: ScheduleItem) -> ScheduleItem:
        item.validate()
        existing = self.get_item(item.id)
        if existing is None:
            raise KeyError(f"Schedule item '{item.id}' was not found.")
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE schedule_items SET
                    title = ?, category = ?, group_id = ?, series_key = ?, series_title = ?,
                    annual_year = ?, start_date = ?, end_date = ?, notice_days = ?,
                    progress = ?, recurrence = ?, milestones_json = ?, checklist_json = ?,
                    notes = ?, paperless_doc_id = ?, paperless_doc_type = ?,
                    paperless_tags_json = ?, paperless_url = ?, updated_at = ?
                WHERE id = ?
                """,
                (
                    item.title,
                    item.category,
                    item.group_id,
                    item.series_key,
                    item.series_title,
                    item.annual_year,
                    item.start_date,
                    item.end_date,
                    item.notice_days,
                    item.progress,
                    item.recurrence,
                    json.dumps([m.to_dict() for m in item.milestones], ensure_ascii=False),
                    json.dumps([c.to_dict() for c in item.checklist], ensure_ascii=False),
                    item.notes,
                    item.paperless.doc_id,
                    item.paperless.doc_type,
                    json.dumps(item.paperless.tags, ensure_ascii=False),
                    item.paperless.url,
                    now,
                    item.id,
                ),
            )
        return item

    def update_annual_series(self, edited_item: ScheduleItem) -> list[ScheduleItem]:
        """Apply shared edits (title, group, month/day window, notice, notes) to every year in a series."""
        edited_item.validate()
        existing = self.get_item(edited_item.id)
        if existing is None:
            raise KeyError(f"Schedule item '{edited_item.id}' was not found.")
        if not existing.series_key:
            return [self.update_item(edited_item)]

        # Strip a trailing "(2027)" year suffix so every year gets clean "<Base Title> (<year>)".
        base_title = edited_item.title.strip()
        if existing.annual_year is not None:
            suffix = f" ({existing.annual_year})"
            if base_title.endswith(suffix):
                base_title = base_title[: -len(suffix)].strip()
        base_title = base_title or (existing.series_title or edited_item.title)

        start_md = edited_item.start_date[5:]
        end_md = edited_item.end_date[5:]
        updated_items: list[ScheduleItem] = []

        for sibling in self.list_items():
            if sibling.series_key != existing.series_key:
                continue
            yr = sibling.annual_year
            if sibling.id == edited_item.id:
                edited_item.series_key = existing.series_key
                edited_item.series_title = base_title
                edited_item.annual_year = yr
                edited_item.title = f"{base_title} ({yr})" if yr is not None else base_title
                updated_items.append(self.update_item(edited_item))
                continue

            if yr is not None:
                sibling.title = f"{base_title} ({yr})"
                sibling.start_date = _safe_year_md(yr, start_md)
                sibling.end_date = _safe_year_md(yr, end_md)
            else:
                sibling.title = base_title
            sibling.series_title = base_title
            sibling.category = edited_item.category
            sibling.group_id = edited_item.group_id
            sibling.notice_days = edited_item.notice_days
            sibling.recurrence = edited_item.recurrence
            sibling.notes = edited_item.notes
            sibling.paperless.doc_type = edited_item.paperless.doc_type
            sibling.paperless.tags = list(edited_item.paperless.tags)
            updated_items.append(self.update_item(sibling))

        return updated_items

    def delete_item(self, item_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM schedule_items WHERE id = ?", (item_id,))
        return cursor.rowcount > 0

    def mark_renewed_and_roll(
        self,
        item_id: str,
        completed_date: str | None = None,
        new_paperless_doc_id: int | None = None,
        note: str = "",
    ) -> tuple[ScheduleItem, RenewalHistoryEntry]:
        """Log completion to history, reset checklist, and roll recurring dates forward."""
        item = self.get_item(item_id)
        if item is None:
            raise KeyError(f"Schedule item '{item_id}' was not found.")

        done_date = completed_date or date.today().isoformat()
        previous_end = item.end_date
        rolled = compute_next_cycle(item.start_date, item.end_date, item.recurrence, item.milestones)

        if rolled is not None and item.annual_year is None:
            new_start, new_end, new_milestones = rolled
            item.start_date = new_start
            item.end_date = new_end
            item.milestones = new_milestones
            item.progress = 0
            item.checklist = [ChecklistItem(text=c.text, done=False) for c in item.checklist]
        else:
            # One-time item or year-pinned annual slot: mark 100% completed in place
            item.progress = 100
            item.checklist = [ChecklistItem(text=c.text, done=True) for c in item.checklist]

        if new_paperless_doc_id is not None:
            item.paperless.doc_id = new_paperless_doc_id

        self.update_item(item)

        history = RenewalHistoryEntry(
            id=f"hist-{uuid.uuid4().hex[:10]}",
            item_id=item.id,
            item_title=item.title,
            completed_date=done_date,
            previous_end_date=previous_end,
            next_end_date=item.end_date,
            notes=note,
            paperless_doc_id=new_paperless_doc_id or item.paperless.doc_id,
        )
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO renewal_history
                (id, item_id, item_title, completed_date, previous_end_date,
                 next_end_date, notes, paperless_doc_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    history.id,
                    history.item_id,
                    history.item_title,
                    history.completed_date,
                    history.previous_end_date,
                    history.next_end_date,
                    history.notes,
                    history.paperless_doc_id,
                ),
            )
        return item, history

    # --- Holiday & Birthday Cards ---

    def list_cards(self) -> list[HolidayCard]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM holiday_cards ORDER BY start_date ASC, title ASC"
            ).fetchall()
        return [
            HolidayCard(
                id=row["id"],
                card_type=row["card_type"],
                title=row["title"],
                start_date=row["start_date"],
                end_date=row["end_date"],
                icon=row["icon"],
                note=row["note"],
            )
            for row in rows
        ]

    def create_card(self, card: HolidayCard) -> HolidayCard:
        card.validate()
        if not card.id:
            card.id = f"card-{uuid.uuid4().hex[:8]}"
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO holiday_cards (id, card_type, title, start_date, end_date, icon, note)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    card.id,
                    card.card_type,
                    card.title,
                    card.start_date,
                    card.end_date,
                    card.icon,
                    card.note,
                ),
            )
        return card

    def update_card(self, card: HolidayCard) -> HolidayCard:
        card.validate()
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE holiday_cards
                SET card_type = ?, title = ?, start_date = ?, end_date = ?, icon = ?, note = ?
                WHERE id = ?
                """,
                (
                    card.card_type,
                    card.title,
                    card.start_date,
                    card.end_date,
                    card.icon,
                    card.note,
                    card.id,
                ),
            )
        if cursor.rowcount == 0:
            raise KeyError(f"Holiday/Birthday card '{card.id}' was not found.")
        return card

    def delete_card(self, card_id: str) -> bool:
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM holiday_cards WHERE id = ?", (card_id,))
        return cursor.rowcount > 0

    # --- App Settings (Portable Config in SQLite) ---

    def get_setting(self, key: str, default: str = "") -> str:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT value FROM app_settings WHERE key = ?", (key,)
            ).fetchone()
        return str(row["value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self._connect() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
                (key, value),
            )

    def get_plan_years(self) -> list[int]:
        """Return all configured Annual Doc Plot Years (defaults to 2026–2030)."""
        raw = self.get_setting("plan_years", "")
        if not raw:
            return list(DEFAULT_PLAN_YEARS)
        parsed = sorted({int(y) for y in json.loads(raw)})
        return parsed or list(DEFAULT_PLAN_YEARS)

    def get_display_start_year(self) -> int:
        """Return the first year shown in the compact 5-year main toolbar window."""
        years = self.get_plan_years()
        raw = self.get_setting("display_start_year", "")
        if raw:
            candidate = int(raw)
            if candidate in years:
                return candidate
        return years[0]

    def set_display_start_year(self, year: int) -> int:
        years = self.get_plan_years()
        if year not in years:
            raise ValueError(f"Display start year {year} is not in configured plan years ({years[0]}–{years[-1]}).")
        self.set_setting("display_start_year", str(year))
        return year

    def add_plan_years(self, new_years: list[int]) -> dict[str, Any]:
        """Add years beyond 2030 (e.g., 2031–2035) and auto-extend existing annual doc series."""
        cleaned: list[int] = []
        for raw_year in new_years:
            yr = int(raw_year)
            if yr < 2020 or yr > 2100:
                raise ValueError(f"Year {yr} is out of range (expected 2020–2100).")
            cleaned.append(yr)
        if not cleaned:
            raise ValueError("Provide at least one year to add.")

        existing_years = self.get_plan_years()
        added_years = sorted({yr for yr in cleaned if yr not in existing_years})
        merged_years = sorted(set(existing_years) | set(cleaned))
        self.set_setting("plan_years", json.dumps(merged_years))

        # Find the latest existing item for each annual series so new years inherit user edits.
        all_items = self.list_items()
        latest_by_series: dict[str, ScheduleItem] = {}
        existing_series_years: set[tuple[str, int]] = set()
        for item in all_items:
            if not item.series_key or item.annual_year is None:
                continue
            existing_series_years.add((item.series_key, item.annual_year))
            prev = latest_by_series.get(item.series_key)
            if prev is None or (item.annual_year > (prev.annual_year or 0)):
                latest_by_series[item.series_key] = item

        created_count = 0
        for series_key, template in latest_by_series.items():
            start_md = template.start_date[5:]
            end_md = template.end_date[5:]
            base_title = template.series_title or template.title
            for year in added_years:
                if (series_key, year) in existing_series_years:
                    continue
                new_milestones: list[Milestone] = []
                for ms in template.milestones:
                    clean_lbl = ms.label
                    if template.annual_year is not None:
                        old_suffix = f" '{str(template.annual_year)[2:]}"
                        if clean_lbl.endswith(old_suffix):
                            clean_lbl = clean_lbl[: -len(old_suffix)]
                    new_milestones.append(
                        Milestone(
                            date=_safe_year_md(year, ms.date[5:]),
                            label=f"{clean_lbl} '{str(year)[2:]}",
                        )
                    )
                new_tags = [
                    "status:active" if t == "status:renewed" else t
                    for t in template.paperless.tags
                ]
                new_item = ScheduleItem(
                    id=f"{series_key}-{year}",
                    title=f"{base_title} ({year})",
                    category=template.category,
                    group_id=template.group_id,
                    series_key=series_key,
                    series_title=base_title,
                    annual_year=year,
                    start_date=_safe_year_md(year, start_md),
                    end_date=_safe_year_md(year, end_md),
                    notice_days=template.notice_days,
                    progress=0,
                    recurrence=template.recurrence,
                    milestones=new_milestones,
                    checklist=[ChecklistItem(text=c.text, done=False) for c in template.checklist],
                    notes=template.notes,
                    paperless=PaperlessLink(
                        doc_id=None,
                        doc_type=template.paperless.doc_type,
                        tags=new_tags,
                        url="",
                    ),
                )
                self.create_item(new_item)
                created_count += 1

        # Enable newly added years on groups that already have the previous max year checked.
        prev_max = max(existing_years)
        if added_years:
            for grp in self.list_groups():
                if prev_max in grp.active_years:
                    self.update_group(grp.id, active_years=grp.active_years + added_years)

        return {
            "planYears": merged_years,
            "addedYears": added_years,
            "createdItemsCount": created_count,
        }

    # --- Renewal History & Full Backup ---

    def list_renewal_history(self) -> list[RenewalHistoryEntry]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT * FROM renewal_history ORDER BY completed_date DESC, id DESC"
            ).fetchall()
        return [
            RenewalHistoryEntry(
                id=row["id"],
                item_id=row["item_id"],
                item_title=row["item_title"],
                completed_date=row["completed_date"],
                previous_end_date=row["previous_end_date"],
                next_end_date=row["next_end_date"],
                notes=row["notes"],
                paperless_doc_id=row["paperless_doc_id"],
            )
            for row in rows
        ]

    def export_full_snapshot(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of the entire local database."""
        return {
            "exportedAt": _utc_now_iso(),
            "planYears": self.get_plan_years(),
            "displayStartYear": self.get_display_start_year(),
            "groups": [g.to_dict() for g in self.list_groups()],
            "items": [i.to_dict() for i in self.list_items()],
            "cards": [c.to_dict() for c in self.list_cards()],
            "history": [h.to_dict() for h in self.list_renewal_history()],
        }

    def import_full_snapshot(self, snapshot: dict[str, Any]) -> dict[str, Any]:
        """Validate and atomically restore a JSON backup snapshot, saving a safety copy first."""
        if not isinstance(snapshot, dict):
            raise ValueError("Backup file must contain a JSON object.")
        if not isinstance(snapshot.get("items"), list) or not isinstance(snapshot.get("groups"), list):
            raise ValueError("Invalid backup format: expected 'groups' and 'items' lists.")

        # 1. Parse and validate everything in memory BEFORE touching SQLite.
        parsed_groups: list[AnnualGroup] = []
        for idx, raw_g in enumerate(snapshot["groups"], start=1):
            if not isinstance(raw_g, dict) or not str(raw_g.get("id", "")).strip():
                raise ValueError(f"Invalid group entry #{idx} in backup file.")
            parsed_groups.append(
                AnnualGroup(
                    id=str(raw_g["id"]).strip(),
                    name=str(raw_g.get("name", f"Annual Group {idx}")).strip() or f"Annual Group {idx}",
                    tag_slug=str(raw_g.get("tagSlug", raw_g.get("tag_slug", f"grp:group-{idx}"))).strip(),
                    color_token=str(raw_g.get("colorVar", raw_g.get("color_token", "var(--chart-6)"))).strip(),
                    visible=bool(raw_g.get("visible", True)),
                    active_years=sorted({int(y) for y in raw_g.get("activeYears", DEFAULT_PLAN_YEARS)}),
                    sort_order=int(raw_g.get("sortOrder", raw_g.get("sort_order", idx))),
                )
            )

        parsed_items: list[ScheduleItem] = []
        for idx, raw_i in enumerate(snapshot["items"], start=1):
            if not isinstance(raw_i, dict):
                raise ValueError(f"Invalid schedule item #{idx} in backup file.")
            milestones = [
                Milestone.from_dict(m)
                for m in raw_i.get("milestones", [])
                if str(m.get("date", "")).strip() and str(m.get("label", "")).strip()
            ]
            checklist = [
                ChecklistItem.from_dict(c)
                for c in raw_i.get("checklist", [])
                if str(c.get("text", "")).strip()
            ]
            raw_year = raw_i.get("annualYear", raw_i.get("annual_year"))
            annual_year = int(raw_year) if raw_year not in (None, "") else None
            raw_group = raw_i.get("groupId", raw_i.get("group_id"))
            group_id = str(raw_group).strip() if raw_group not in (None, "") else None
            item = ScheduleItem(
                id=str(raw_i.get("id", "")).strip() or f"ev-{uuid.uuid4().hex[:10]}",
                title=str(raw_i.get("title", "")).strip(),
                category=str(raw_i.get("category", "contract")).strip(),
                start_date=str(raw_i.get("start", raw_i.get("start_date", ""))).strip(),
                end_date=str(raw_i.get("end", raw_i.get("end_date", ""))).strip(),
                notice_days=int(raw_i.get("noticeDays", raw_i.get("notice_days", 0))),
                progress=int(raw_i.get("progress", 0)),
                recurrence=str(raw_i.get("recurrence", "One-Time (Temporary)")).strip(),
                group_id=group_id,
                series_key=raw_i.get("seriesKey", raw_i.get("series_key")) or None,
                series_title=raw_i.get("seriesTitle", raw_i.get("series_title")) or None,
                annual_year=annual_year,
                milestones=milestones,
                checklist=checklist,
                notes=str(raw_i.get("notes", "")),
                paperless=PaperlessLink.from_dict(raw_i.get("paperless")),
            )
            item.validate()
            parsed_items.append(item)

        parsed_cards: list[HolidayCard] = []
        for idx, raw_c in enumerate(snapshot.get("cards", []), start=1):
            if not isinstance(raw_c, dict):
                raise ValueError(f"Invalid holiday/birthday card #{idx} in backup file.")
            start_d = str(raw_c.get("date", raw_c.get("start_date", ""))).strip()
            end_d = str(raw_c.get("end", raw_c.get("end_date", start_d))).strip() or start_d
            card = HolidayCard(
                id=str(raw_c.get("id", "")).strip() or f"card-{uuid.uuid4().hex[:8]}",
                card_type=str(raw_c.get("type", raw_c.get("card_type", "holiday"))).strip(),
                title=str(raw_c.get("title", "")).strip(),
                start_date=start_d,
                end_date=end_d,
                icon=str(raw_c.get("icon", "🗓️")).strip() or "🗓️",
                note=str(raw_c.get("note", "")).strip(),
            )
            card.validate()
            parsed_cards.append(card)

        parsed_history: list[RenewalHistoryEntry] = []
        for raw_h in snapshot.get("history", []):
            if not isinstance(raw_h, dict):
                continue
            raw_doc = raw_h.get("paperlessDocId", raw_h.get("paperless_doc_id"))
            parsed_history.append(
                RenewalHistoryEntry(
                    id=str(raw_h.get("id", "")).strip() or f"hist-{uuid.uuid4().hex[:10]}",
                    item_id=str(raw_h.get("itemId", raw_h.get("item_id", ""))).strip(),
                    item_title=str(raw_h.get("itemTitle", raw_h.get("item_title", ""))).strip(),
                    completed_date=str(raw_h.get("completedDate", raw_h.get("completed_date", ""))).strip(),
                    previous_end_date=str(raw_h.get("previousEndDate", raw_h.get("previous_end_date", ""))).strip(),
                    next_end_date=str(raw_h.get("nextEndDate", raw_h.get("next_end_date", ""))).strip(),
                    notes=str(raw_h.get("notes", "")),
                    paperless_doc_id=int(raw_doc) if raw_doc not in (None, "") else None,
                )
            )

        # Infer plan_years cleanly even when importing an older backup file without planYears
        inferred_years = set(DEFAULT_PLAN_YEARS)
        for y in snapshot.get("planYears", []):
            inferred_years.add(int(y))
        for g in parsed_groups:
            inferred_years.update(g.active_years)
        for i in parsed_items:
            if i.annual_year is not None:
                inferred_years.add(i.annual_year)
        restored_plan_years = sorted(inferred_years)

        raw_start = snapshot.get("displayStartYear")
        restored_start = int(raw_start) if raw_start in restored_plan_years else restored_plan_years[0]

        # 2. Write an automatic safety backup of the current DB before overwriting.
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        safety_path = self.db_path.parent / f"schedule_before_restore_{stamp}.json"
        safety_path.write_text(
            json.dumps(self.export_full_snapshot(), ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        # 3. Atomically replace tables inside a single SQLite transaction.
        now = _utc_now_iso()
        with self._connect() as conn:
            conn.execute("DELETE FROM annual_groups")
            conn.execute("DELETE FROM schedule_items")
            conn.execute("DELETE FROM holiday_cards")
            conn.execute("DELETE FROM renewal_history")

            for group in parsed_groups:
                conn.execute(
                    """
                    INSERT INTO annual_groups
                    (id, name, tag_slug, color_token, visible, active_years_json, sort_order)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        group.id,
                        group.name,
                        group.tag_slug,
                        group.color_token,
                        1 if group.visible else 0,
                        json.dumps(sorted(set(group.active_years))),
                        group.sort_order,
                    ),
                )

            for item in parsed_items:
                conn.execute(
                    """
                    INSERT INTO schedule_items (
                        id, title, category, group_id, series_key, series_title, annual_year,
                        start_date, end_date, notice_days, progress, recurrence,
                        milestones_json, checklist_json, notes,
                        paperless_doc_id, paperless_doc_type, paperless_tags_json, paperless_url,
                        created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        item.id,
                        item.title,
                        item.category,
                        item.group_id,
                        item.series_key,
                        item.series_title,
                        item.annual_year,
                        item.start_date,
                        item.end_date,
                        item.notice_days,
                        item.progress,
                        item.recurrence,
                        json.dumps([m.to_dict() for m in item.milestones], ensure_ascii=False),
                        json.dumps([c.to_dict() for c in item.checklist], ensure_ascii=False),
                        item.notes,
                        item.paperless.doc_id,
                        item.paperless.doc_type,
                        json.dumps(item.paperless.tags, ensure_ascii=False),
                        item.paperless.url,
                        now,
                        now,
                    ),
                )

            for card in parsed_cards:
                conn.execute(
                    """
                    INSERT INTO holiday_cards (id, card_type, title, start_date, end_date, icon, note)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (card.id, card.card_type, card.title, card.start_date, card.end_date, card.icon, card.note),
                )

            for h in parsed_history:
                conn.execute(
                    """
                    INSERT INTO renewal_history
                    (id, item_id, item_title, completed_date, previous_end_date,
                     next_end_date, notes, paperless_doc_id)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        h.id,
                        h.item_id,
                        h.item_title,
                        h.completed_date,
                        h.previous_end_date,
                        h.next_end_date,
                        h.notes,
                        h.paperless_doc_id,
                    ),
                )

            conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
                ("plan_years", json.dumps(restored_plan_years)),
            )
            conn.execute(
                "INSERT OR REPLACE INTO app_settings (key, value) VALUES (?, ?)",
                ("display_start_year", str(restored_start)),
            )

        return {
            "groups": len(parsed_groups),
            "items": len(parsed_items),
            "cards": len(parsed_cards),
            "history": len(parsed_history),
            "safetyBackupFile": safety_path.name,
        }


def _build_starter_items() -> list[ScheduleItem]:
    """Build clean starter examples matching the approved Project 233 mockup."""
    items: list[ScheduleItem] = []

    annual_templates = [
        (
            "grp-1", "grp:saisei", "g1-farm-plan", "Farm Plan (営農計画書)",
            "02-01", "03-31", 21,
            [("03-10", "Draft Review"), ("03-31", "Submit")],
            ["Confirm plot crop rotation from Project 234", "Fill 営農計画書 form & stamp", "Submit & archive copy in Paperless-ngx"],
            "Annual farming plan submission. Prepare early before March tax/rent rush.",
        ),
        (
            "grp-1", "grp:saisei", "g1-spring-doc", "Spring Doc #2 (春期提出書類)",
            "04-01", "04-30", 14,
            [("04-30", "Submit")],
            ["Prepare required spring submission form", "Submit & archive copy in Paperless-ngx"],
            "Annual spring submission slot #2 (click left title to rename to your exact document).",
        ),
        (
            "grp-1", "grp:saisei", "g1-planting", "Planting Report (作付報告書)",
            "05-15", "06-30", 21,
            [("06-15", "Field Check"), ("06-30", "Submit")],
            ["Verify actual planted acreage per plot", "Submit 作付報告書"],
            "Annual planting confirmation document.",
        ),
        (
            "grp-1", "grp:saisei", "g1-subsidy", "Grant Application (交付申請書)",
            "07-15", "08-31", 14,
            [("08-31", "App Cutoff")],
            ["Gather receipts & bank account confirmation", "Submit 交付申請書 before Aug 31"],
            "Annual grant application window.",
        ),
        (
            "grp-1", "grp:saisei", "g1-autumn-doc", "Autumn Doc #5 (秋期提出書類)",
            "09-01", "09-30", 14,
            [("09-30", "Submit")],
            ["Prepare autumn submission form", "Submit & archive copy in Paperless-ngx"],
            "Annual autumn submission slot #5 (click left title to rename to your exact document).",
        ),
        (
            "grp-1", "grp:saisei", "g1-late-autumn-doc", "Pre-Year-End Doc #6 (年末前提出書類)",
            "10-15", "11-15", 14,
            [("11-15", "Submit")],
            ["Prepare pre-year-end submission form", "Submit & archive copy in Paperless-ngx"],
            "Annual pre-year-end submission slot #6 (click left title to rename to your exact document).",
        ),
        (
            "grp-1", "grp:saisei", "g1-yearend", "Year-End Report (実績報告書)",
            "11-15", "12-25", 14,
            [("12-25", "Final Report")],
            ["Export harvest & work log summary from Project 234", "Submit before year-end closure"],
            "Final annual report due before office closes for 年末年始.",
        ),
        (
            "grp-2", "grp:municipal", "g2-property", "Fixed Asset / Land Use Confirmation",
            "04-15", "05-31", 14,
            [("05-31", "Confirm")],
            ["Verify municipal tax & land ledger notice", "Archive receipt in Paperless-ngx"],
            "Annual municipal land/property document check.",
        ),
        (
            "grp-2", "grp:municipal", "g2-committee", "Agricultural Committee Report (農地利用報告)",
            "09-15", "10-31", 14,
            [("10-31", "Submit")],
            ["Review leased & owned parcel status", "Submit annual report"],
            "Annual land utilization status report.",
        ),
        (
            "grp-3", "grp:tax-labor", "g3-withholding", "Withholding Tax & Statutory Summary (法定調書)",
            "01-05", "01-31", 10,
            [("01-31", "Jan 31 Cutoff")],
            ["Compile annual withholding statements", "File via e-Tax before Jan 31"],
            "Annual January statutory filing.",
        ),
        (
            "grp-3", "grp:tax-labor", "g3-labor", "Annual Insurance / Labor Renewal (年度更新)",
            "06-01", "07-10", 14,
            [("07-10", "Jul 10 Cutoff")],
            ["Calculate annual payroll totals", "Submit renewal & pay premium"],
            "Annual renewal window (June 1 – July 10).",
        ),
    ]

    for grp_id, tag_slug, skey, stitle, start_md, end_md, notice, _ms_mds, _steps, note in annual_templates:
        for year in DEFAULT_PLAN_YEARS:
            is_past = year == 2026 and end_md < "12-23"
            items.append(
                ScheduleItem(
                    id=f"{skey}-{year}",
                    title=f"{stitle} ({year})",
                    category="submission",
                    group_id=grp_id,
                    series_key=skey,
                    series_title=stitle,
                    annual_year=year,
                    start_date=f"{year}-{start_md}",
                    end_date=f"{year}-{end_md}",
                    notice_days=notice,
                    progress=100 if is_past else (80 if year == 2026 else 0),
                    recurrence="Annual (5Y Plan-Ahead)",
                    milestones=[],
                    checklist=[],
                    notes=note,
                    paperless=PaperlessLink(
                        doc_id=220 if (year == 2026 and grp_id == "grp-1") else None,
                        doc_type="Annual Submission Doc",
                        tags=["233-sync", "cat:submission", tag_slug, "status:renewed" if is_past else "status:active"],
                    ),
                )
            )

    items.extend(
        [
            ScheduleItem(
                id="rent-1",
                title="Building Rental Contract (2-Year Term)",
                category="contract",
                start_date="2025-04-01",
                end_date="2027-03-31",
                notice_days=60,
                progress=86,
                recurrence="Every 2 Years (Auto-roll)",
                milestones=[],
                checklist=[],
                notes="Notice deadline is 2027-01-30 (60 days prior to March 31 expiry).",
                paperless=PaperlessLink(142, "Rental Contract", ["233-sync", "cat:contract", "status:active"]),
            ),
            ScheduleItem(
                id="ins-1",
                title="Business & Fire Insurance Policy",
                category="contract",
                start_date="2026-06-01",
                end_date="2027-05-31",
                notice_days=30,
                progress=56,
                recurrence="Annual",
                milestones=[],
                checklist=[],
                notes="Annual coverage renewal; 30-day notice window.",
                paperless=PaperlessLink(188, "Insurance Policy", ["233-sync", "cat:contract", "status:active"]),
            ),
            ScheduleItem(
                id="license-1",
                title="Driver's License Renewal (Gold / 5-Year)",
                category="official",
                start_date="2023-05-15",
                end_date="2028-06-15",
                notice_days=60,
                progress=70,
                recurrence="Every 5 Years (Birthday Window)",
                milestones=[],
                checklist=[],
                notes="Window opens 1 month before birthday and closes 1 month after.",
                paperless=PaperlessLink(89, "Driver License", ["233-sync", "cat:official", "status:active"]),
            ),
            ScheduleItem(
                id="tax-2026",
                title="FY2026 Tax Return Submission Timeline",
                category="official",
                start_date="2027-01-15",
                end_date="2027-03-15",
                notice_days=30,
                progress=15,
                recurrence="Annual",
                milestones=[],
                checklist=[],
                notes="Preparation opens mid-January; hard filing deadline is March 15.",
                paperless=PaperlessLink(204, "Tax Return", ["233-sync", "cat:official", "status:action-needed"]),
            ),
            ScheduleItem(
                id="subsidy-1",
                title="Government Subsidy — Application & Report",
                category="temporary",
                start_date="2027-02-01",
                end_date="2027-06-30",
                notice_days=21,
                progress=10,
                recurrence="One-Time (Temporary)",
                milestones=[],
                checklist=[],
                notes="Strict government window; missing the report deadline forfeits reimbursement.",
                paperless=PaperlessLink(215, "Government Subsidy", ["233-sync", "cat:event", "status:active"]),
            ),
            ScheduleItem(
                id="proj-211d",
                title="Project 211_D — Receipt OCR & FM17 Goal",
                category="project",
                start_date="2026-10-01",
                end_date="2027-06-30",
                notice_days=30,
                progress=45,
                recurrence="Project Milestone",
                milestones=[],
                checklist=[],
                notes="Shared core/ package powering Browser UI + FileMaker 17 Runtime.",
                paperless=PaperlessLink(None, "Project Spec", ["233-sync", "cat:project", "proj:211_D"]),
            ),
            ScheduleItem(
                id="proj-231",
                title="Project 231 — Local 16GB-VRAM Accounting RAG",
                category="project",
                start_date="2027-01-10",
                end_date="2027-09-30",
                notice_days=30,
                progress=10,
                recurrence="Project Milestone",
                milestones=[],
                checklist=[],
                notes="Local accounting Q&A over Obsidian notes & Paperless-ngx PDFs.",
                paperless=PaperlessLink(None, "Project Spec", ["233-sync", "cat:project", "proj:231"]),
            ),
            ScheduleItem(
                id="proj-233",
                title="Project 233 — Visual Schedule App (Ph 1 & 2)",
                category="project",
                start_date="2026-12-23",
                end_date="2027-04-30",
                notice_days=14,
                progress=50,
                recurrence="Project Milestone",
                milestones=[],
                checklist=[],
                notes="Phase 1 local browser app running on SQLite; Phase 2 Paperless-ngx sync next.",
                paperless=PaperlessLink(None, "Project Spec", ["233-sync", "cat:project", "proj:233"]),
            ),
        ]
    )
    return items


def _build_starter_cards() -> list[HolidayCard]:
    return [
        HolidayCard("c0", "holiday", "Christmas / Year-End Prep", "2026-12-25", "2026-12-25", "🎄", "Confirm year-end office closures."),
        HolidayCard("c1", "holiday", "New Year's Holidays (年末年始)", "2027-01-01", "2027-01-03", "🎍", "Banks & government offices closed."),
        HolidayCard("c2", "birthday", "Family Birthday — Mom", "2027-02-14", "2027-02-14", "🎂", "Send gift 3 days ahead."),
        HolidayCard("c7", "holiday", "Vernal Equinox Day (春分の日)", "2027-03-21", "2027-03-22", "🌸", "National holiday right after tax deadline."),
        HolidayCard("c3", "holiday", "Golden Week (GW)", "2027-04-29", "2027-05-05", "🎏", "Avoid scheduling contract deadlines during GW."),
        HolidayCard("c4", "birthday", "My Birthday (License Anchor)", "2027-05-15", "2027-05-15", "🎉", "Driver license renewal cycles anchor to this date."),
        HolidayCard("c5", "holiday", "Obon Holidays (お盆)", "2027-08-13", "2027-08-16", "🏮", "Many offices & clinics closed."),
        HolidayCard("c6", "holiday", "Year-End Cutoff (仕事納め)", "2027-12-28", "2027-12-31", "🗓️", "Final banking day of 2027."),
    ]
