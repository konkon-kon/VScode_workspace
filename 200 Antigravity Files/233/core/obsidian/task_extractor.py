"""Read-only Obsidian task extractor for Project Goal Timeline items.

Safety guarantee: this module NEVER writes, modifies, renames, or deletes any
file inside the Obsidian vault (which may be a live Synology Drive junction).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

# Matches: > [!todo]+ [ ] 2026-12-17 | Title (Human)
CALLOUT_TASK_RE = re.compile(
    r"^\s*>\s*\[!(?P<kind>todo|bug)\][+-]?\s*\[\s\]\s*(?P<rest>.+?)\s*$",
    re.IGNORECASE,
)

# Matches: - [ ] Task text  or  * [ ] Task text
CHECKBOX_TASK_RE = re.compile(r"^\s*[-*]\s*\[\s\]\s+(?P<rest>.+?)\s*$")

# Matches leading date separator: 2026-12-17 | Title
DATE_PREFIX_RE = re.compile(r"^(?P<date>\d{4}-\d{2}-\d{2})\s*\|\s*(?P<title>.+)$")

# Matches trailing owner marker: Title (Human) or Title (AI)
OWNER_SUFFIX_RE = re.compile(r"^(?P<title>.+?)\s*\((?P<owner>Human|AI)\)\s*$", re.IGNORECASE)

# Matches project IDs like 211_D, 231, 233, 234, 285
PROJECT_ID_RE = re.compile(r"\b(\d{3}(?:_[A-Za-z0-9]+)?)\b")

# Blank template strings in Design and Feature Requests notes that should never be listed
PLACEHOLDER_SNIPPETS = (
    "(write your next",
    "yyyy-mm-dd",
    "(describe what you want",
)


@dataclass(frozen=True)
class ObsidianTask:
    """One unfinished task read from an Obsidian project note."""

    project_id: str
    priority: str
    priority_rank: int
    kind: str
    title: str
    owner: str
    created_date: str
    source_file: str
    line_number: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "projectId": self.project_id,
            "priority": self.priority,
            "priorityRank": self.priority_rank,
            "kind": self.kind,
            "title": self.title,
            "owner": self.owner,
            "createdDate": self.created_date,
            "sourceFile": self.source_file,
            "lineNumber": self.line_number,
        }


def resolve_obsidian_vault_path(
    configured_path: str,
    project_root: Path,
) -> tuple[Path | None, str]:
    """Locate the Obsidian vault folder cleanly both inside and outside VScode_workapace.

    Resolution order:
    1. Explicit user-configured path from Settings (works anywhere / portable).
    2. Sibling workspace folder `../../Obsidian Notes AI Agent project`.
    3. Standard Synology Drive Obsidian folder under the user's home directory.
    """
    cleaned = (configured_path or "").strip()
    if cleaned:
        custom = Path(cleaned)
        return (custom, "custom") if custom.is_dir() else (custom, "custom-missing")

    workspace_candidate = project_root.resolve().parent.parent / "Obsidian Notes AI Agent project"
    if workspace_candidate.is_dir():
        return workspace_candidate, "workspace-auto"

    synology_candidate = (
        Path.home()
        / "SynologyDrive"
        / "009Folders"
        / "03_txt_NMB"
        / "Obsidian"
        / "Obsidian Notes AI Agent project"
    )
    if synology_candidate.is_dir():
        return synology_candidate, "synology-auto"

    return None, "not-found"


def detect_project_id(title: str, tags: list[str] | None = None) -> str | None:
    """Infer a project prefix (e.g., 211_D, 231, 233, 234) from tags or item title."""
    for tag in tags or []:
        if tag.lower().startswith("proj:"):
            candidate = tag.split(":", 1)[1].strip()
            if candidate:
                return candidate
    match = PROJECT_ID_RE.search(title or "")
    return match.group(1) if match else None


def _is_placeholder(text: str) -> bool:
    lowered = text.lower()
    return any(snippet in lowered for snippet in PLACEHOLDER_SNIPPETS)


def _classify_priority(kind: str, title: str, owner: str, source_file: str) -> tuple[str, int]:
    """Assign a human-readable priority tier (P0..P3) based on explicit cues and source note."""
    upper = title.upper()
    if kind == "bug" or any(tok in upper for tok in ("P0", "[HIGH]", "URGENT", "CRITICAL", "BLOCKER")):
        return "P0", 0
    if any(tok in upper for tok in ("P3", "OPTIONAL", "LATER", "NICE TO HAVE")):
        return "P3", 3
    if (
        "P1" in upper
        or "ACTIVE_TASKS" in source_file.upper()
        or owner.lower() == "human"
        or "NEXT" in upper
    ):
        return "P1", 1
    return "P2", 2


def _clean_task_text(raw_text: str) -> tuple[str, str, str]:
    """Extract optional leading YYYY-MM-DD date and trailing (Human)/(AI) owner."""
    created_date = ""
    text = raw_text.strip()

    date_match = DATE_PREFIX_RE.match(text)
    if date_match:
        created_date = date_match.group("date")
        text = date_match.group("title").strip()

    owner = ""
    owner_match = OWNER_SUFFIX_RE.match(text)
    if owner_match:
        text = owner_match.group("title").strip()
        owner = owner_match.group("owner").title()
        if owner.lower() == "ai":
            owner = "AI"

    # Strip bold markdown wrappers for clean display
    text = text.replace("**", "").strip()
    return text, created_date, owner


def _list_project_notes(vault_path: Path, project_id: str) -> list[Path]:
    """Return active Obsidian markdown notes matching `<project_id>   *.md` (read-only)."""
    prefix = f"{project_id}   "
    matched: list[Path] = []
    for entry in sorted(vault_path.iterdir()):
        if not entry.is_file() or entry.suffix.lower() != ".md":
            continue
        if "_Conflict" in entry.name:
            continue
        if not entry.name.startswith(prefix):
            continue
        matched.append(entry)

    # Sort Active_Tasks first, then Design and Feature Requests, then 000_*/00_* hub notes
    def note_order(note: Path) -> tuple[int, str]:
        name_lower = note.name.lower()
        if "active_tasks" in name_lower:
            return (0, note.name)
        if "design and feature requests" in name_lower:
            return (1, note.name)
        if name_lower.startswith((f"{prefix.lower()}000_", f"{prefix.lower()}00_")) or "00_start_here" in name_lower:
            return (2, note.name)
        return (3, note.name)

    return sorted(matched, key=note_order)


def extract_project_tasks(vault_path: Path, project_id: str) -> list[ObsidianTask]:
    """Extract and prioritize unfinished tasks for one project from Obsidian notes (read-only)."""
    if not vault_path.is_dir() or not project_id.strip():
        return []

    tasks: list[ObsidianTask] = []
    for note_path in _list_project_notes(vault_path, project_id.strip()):
        text = note_path.read_text(encoding="utf-8", errors="replace")
        for line_number, line in enumerate(text.splitlines(), start=1):
            callout_match = CALLOUT_TASK_RE.match(line)
            if callout_match:
                raw_rest = callout_match.group("rest")
                if _is_placeholder(raw_rest):
                    continue
                kind = callout_match.group("kind").lower()
                title, created_date, owner = _clean_task_text(raw_rest)
                if not title:
                    continue
                priority, rank = _classify_priority(kind, title, owner, note_path.name)
                tasks.append(
                    ObsidianTask(
                        project_id=project_id,
                        priority=priority,
                        priority_rank=rank,
                        kind=kind,
                        title=title,
                        owner=owner,
                        created_date=created_date,
                        source_file=note_path.name,
                        line_number=line_number,
                    )
                )
                continue

            checkbox_match = CHECKBOX_TASK_RE.match(line)
            if checkbox_match:
                raw_rest = checkbox_match.group("rest")
                if _is_placeholder(raw_rest):
                    continue
                title, created_date, owner = _clean_task_text(raw_rest)
                if not title:
                    continue
                priority, rank = _classify_priority("checkbox", title, owner, note_path.name)
                tasks.append(
                    ObsidianTask(
                        project_id=project_id,
                        priority=priority,
                        priority_rank=rank,
                        kind="checkbox",
                        title=title,
                        owner=owner,
                        created_date=created_date,
                        source_file=note_path.name,
                        line_number=line_number,
                    )
                )

    tasks.sort(key=lambda t: (t.priority_rank, t.source_file, t.line_number))
    return tasks
