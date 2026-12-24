"""Typed domain models for Project 233 schedule items, groups, and holiday cards."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any

VALID_CATEGORIES = ("submission", "project", "contract", "official", "temporary")


def parse_iso_date(value: str, field_name: str = "date") -> date:
    """Parse a YYYY-MM-DD string into a date, raising a clear error on failure."""
    cleaned = (value or "").strip()
    try:
        return date.fromisoformat(cleaned)
    except ValueError as error:
        raise ValueError(
            f"Invalid {field_name} '{value}': expected YYYY-MM-DD format (e.g., 2027-03-31)."
        ) from error


@dataclass
class Milestone:
    """A single draggable checkpoint marker plotted on Gantt, Roadmap, and Calendar."""

    date: str
    label: str

    def to_dict(self) -> dict[str, str]:
        return {"date": self.date, "label": self.label}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Milestone:
        milestone_date = str(raw.get("date", "")).strip()
        label = str(raw.get("label", "")).strip()
        parse_iso_date(milestone_date, "milestone.date")
        return cls(date=milestone_date, label=label)


@dataclass
class ChecklistItem:
    """One reusable preparation or renewal step."""

    text: str
    done: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {"text": self.text, "done": self.done}

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> ChecklistItem:
        return cls(text=str(raw.get("text", "")).strip(), done=bool(raw.get("done", False)))


@dataclass
class PaperlessLink:
    """Day-1 nullable Paperless-ngx metadata so Phase 2 sync needs zero schema rewrite."""

    doc_id: int | None = None
    doc_type: str = ""
    tags: list[str] = field(default_factory=list)
    url: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "docId": self.doc_id,
            "docType": self.doc_type,
            "tags": list(self.tags),
            "url": self.url,
        }

    @classmethod
    def from_dict(cls, raw: dict[str, Any] | None) -> PaperlessLink:
        if not raw:
            return cls()
        raw_doc_id = raw.get("docId", raw.get("doc_id"))
        doc_id = int(raw_doc_id) if raw_doc_id not in (None, "") else None
        raw_tags = raw.get("tags", [])
        tags = [str(tag).strip() for tag in raw_tags if str(tag).strip()]
        return cls(
            doc_id=doc_id,
            doc_type=str(raw.get("docType", raw.get("doc_type", ""))).strip(),
            tags=tags,
            url=str(raw.get("url", "")).strip(),
        )


@dataclass
class AnnualGroup:
    """One of the customizable 5-year Annual Doc Plot Groups (e.g., 再生協議会)."""

    id: str
    name: str
    tag_slug: str
    color_token: str
    visible: bool
    active_years: list[int]
    sort_order: int = 0

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "tagSlug": self.tag_slug,
            "colorVar": self.color_token,
            "visible": self.visible,
            "activeYears": list(self.active_years),
            "sortOrder": self.sort_order,
        }


@dataclass
class ScheduleItem:
    """A contract term, official renewal, project goal, or annual doc submission."""

    id: str
    title: str
    category: str
    start_date: str
    end_date: str
    notice_days: int = 30
    progress: int = 0
    recurrence: str = "One-Time (Temporary)"
    group_id: str | None = None
    series_key: str | None = None
    series_title: str | None = None
    annual_year: int | None = None
    milestones: list[Milestone] = field(default_factory=list)
    checklist: list[ChecklistItem] = field(default_factory=list)
    notes: str = ""
    paperless: PaperlessLink = field(default_factory=PaperlessLink)

    def validate(self) -> None:
        """Verify core invariants with actionable error messages."""
        if not self.title.strip():
            raise ValueError("Schedule item title cannot be empty.")
        if self.category not in VALID_CATEGORIES:
            allowed = ", ".join(VALID_CATEGORIES)
            raise ValueError(f"Unknown category '{self.category}'. Expected one of: {allowed}.")
        start = parse_iso_date(self.start_date, "start_date")
        end = parse_iso_date(self.end_date, "end_date")
        if end < start:
            raise ValueError(
                f"End date ({self.end_date}) cannot be earlier than start date ({self.start_date})."
            )
        if self.notice_days < 0 or self.notice_days > 365:
            raise ValueError(f"notice_days must be between 0 and 365 (got {self.notice_days}).")
        if self.progress < 0 or self.progress > 100:
            raise ValueError(f"progress must be between 0 and 100 (got {self.progress}).")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "title": self.title,
            "category": self.category,
            "start": self.start_date,
            "end": self.end_date,
            "noticeDays": self.notice_days,
            "progress": self.progress,
            "recurrence": self.recurrence,
            "groupId": self.group_id,
            "seriesKey": self.series_key,
            "seriesTitle": self.series_title,
            "annualYear": self.annual_year,
            "milestones": [m.to_dict() for m in self.milestones],
            "checklist": [c.to_dict() for c in self.checklist],
            "notes": self.notes,
            "paperless": self.paperless.to_dict(),
        }


@dataclass
class HolidayCard:
    """Lightweight Holiday or Birthday visual context card."""

    id: str
    card_type: str
    title: str
    start_date: str
    end_date: str
    icon: str = "🗓️"
    note: str = ""

    def validate(self) -> None:
        if not self.title.strip():
            raise ValueError("Holiday/Birthday card title cannot be empty.")
        start = parse_iso_date(self.start_date, "start_date")
        end = parse_iso_date(self.end_date, "end_date")
        if end < start:
            raise ValueError(
                f"Card end date ({self.end_date}) cannot be earlier than start date ({self.start_date})."
            )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "type": self.card_type,
            "title": self.title,
            "date": self.start_date,
            "end": self.end_date,
            "icon": self.icon,
            "note": self.note,
        }


@dataclass
class RenewalHistoryEntry:
    """Immutable audit record created when a user marks an item renewed and rolls forward."""

    id: str
    item_id: str
    item_title: str
    completed_date: str
    previous_end_date: str
    next_end_date: str
    notes: str = ""
    paperless_doc_id: int | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "itemId": self.item_id,
            "itemTitle": self.item_title,
            "completedDate": self.completed_date,
            "previousEndDate": self.previous_end_date,
            "nextEndDate": self.next_end_date,
            "notes": self.notes,
            "paperlessDocId": self.paperless_doc_id,
        }


@dataclass(frozen=True)
class EventStatus:
    """Calculated traffic-light urgency summary for an event."""

    label: str
    color_token: str
    days_left: int
    notice_start_date: str | None
