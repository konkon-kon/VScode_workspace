"""RFC 5545 .ics calendar exporter for Project 233 schedules and notice windows."""

from __future__ import annotations

from datetime import date, datetime, timedelta

from core.schedule import HolidayCard, ScheduleItem, compute_notice_start_date, parse_iso_date


def _escape_ics_text(value: str) -> str:
    """Escape characters that have special meaning in RFC 5545 text fields."""
    return (
        value.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
    )


def _format_all_day(iso_date: str) -> str:
    return parse_iso_date(iso_date).strftime("%Y%m%d")


def _next_day_all_day(iso_date: str) -> str:
    # RFC 5545 all-day DTEND is exclusive (next calendar day).
    next_day = parse_iso_date(iso_date) + timedelta(days=1)
    return next_day.strftime("%Y%m%d")


def _build_vevent(
    uid: str,
    summary: str,
    start_iso: str,
    end_iso: str,
    description: str,
    dtstamp: str,
) -> list[str]:
    return [
        "BEGIN:VEVENT",
        f"UID:{uid}@project-233.local",
        f"DTSTAMP:{dtstamp}",
        f"DTSTART;VALUE=DATE:{_format_all_day(start_iso)}",
        f"DTEND;VALUE=DATE:{_next_day_all_day(end_iso)}",
        f"SUMMARY:{_escape_ics_text(summary)}",
        f"DESCRIPTION:{_escape_ics_text(description)}",
        "END:VEVENT",
    ]


def export_items_to_ics(
    items: list[ScheduleItem],
    cards: list[HolidayCard] | None = None,
    include_notice_events: bool = True,
) -> str:
    """Export schedule items (and optional notice windows / holiday cards) to an .ics string."""
    dtstamp = datetime.now().strftime("%Y%m%dT%H%M%SZ")
    lines: list[str] = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Project 233//Visual Schedule Manager//EN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:Project 233 Schedule",
    ]

    for item in items:
        desc_parts = [
            f"Category: {item.category}",
            f"Term: {item.start_date} to {item.end_date}",
            f"Recurrence: {item.recurrence}",
        ]
        if item.notes:
            desc_parts.append(f"Notes: {item.notes}")
        if item.checklist:
            steps = "\n".join(f"- [{'x' if c.done else ' '}] {c.text}" for c in item.checklist)
            desc_parts.append(f"Checklist:\n{steps}")
        if item.paperless.doc_id is not None:
            desc_parts.append(f"Paperless-ngx Doc #{item.paperless.doc_id}")
        description = "\n".join(desc_parts)

        lines.extend(
            _build_vevent(
                uid=f"due-{item.id}",
                summary=f"[DUE] {item.title}",
                start_iso=item.end_date,
                end_iso=item.end_date,
                description=description,
                dtstamp=dtstamp,
            )
        )

        if include_notice_events and item.notice_days > 0:
            notice_start = compute_notice_start_date(item.end_date, item.notice_days)
            if notice_start is not None:
                lines.extend(
                    _build_vevent(
                        uid=f"notice-{item.id}",
                        summary=f"[Notice {item.notice_days}d] {item.title}",
                        start_iso=notice_start,
                        end_iso=notice_start,
                        description=f"Action window opens ({item.notice_days} days before {item.end_date}).\n{description}",
                        dtstamp=dtstamp,
                    )
                )

    for card in cards or []:
        lines.extend(
            _build_vevent(
                uid=f"card-{card.id}",
                summary=f"{card.icon} {card.title}",
                start_iso=card.start_date,
                end_iso=card.end_date,
                description=card.note or card.card_type,
                dtstamp=dtstamp,
            )
        )

    lines.append("END:VCALENDAR")
    # RFC 5545 specifies CRLF line endings
    return "\r\n".join(lines) + "\r\n"


def default_ics_filename(prefix: str = "project_233_schedule") -> str:
    return f"{prefix}_{date.today().isoformat()}.ics"
