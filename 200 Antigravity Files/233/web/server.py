"""Local HTTP + JSON API server for Project 233 (zero external dependencies)."""

from __future__ import annotations

import argparse
import json
import mimetypes
import webbrowser
from datetime import date
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, unquote, urlparse

from core.export import default_ics_filename, export_items_to_ics
from core.obsidian import extract_project_tasks, resolve_obsidian_vault_path
from core.schedule import (
    DEFAULT_PLAN_YEARS,
    ChecklistItem,
    HolidayCard,
    Milestone,
    PaperlessLink,
    ScheduleItem,
    ScheduleRepository,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
STATIC_DIR = Path(__file__).resolve().parent / "static"
DEFAULT_DB_PATH = PROJECT_ROOT / "data" / "schedule.db"


def _parse_item_payload(payload: dict[str, Any], item_id: str = "") -> ScheduleItem:
    """Convert incoming JSON payload into a validated ScheduleItem dataclass."""
    milestones = [
        Milestone.from_dict(m)
        for m in payload.get("milestones", [])
        if str(m.get("date", "")).strip() and str(m.get("label", "")).strip()
    ]
    checklist = [
        ChecklistItem.from_dict(c)
        for c in payload.get("checklist", [])
        if str(c.get("text", "")).strip()
    ]
    raw_year = payload.get("annualYear")
    annual_year = int(raw_year) if raw_year not in (None, "") else None
    raw_group = payload.get("groupId")
    group_id = str(raw_group).strip() if raw_group not in (None, "") else None

    return ScheduleItem(
        id=item_id or str(payload.get("id", "")).strip(),
        title=str(payload.get("title", "")).strip(),
        category=str(payload.get("category", "contract")).strip(),
        start_date=str(payload.get("start", payload.get("start_date", ""))).strip(),
        end_date=str(payload.get("end", payload.get("end_date", ""))).strip(),
        notice_days=int(payload.get("noticeDays", payload.get("notice_days", 0))),
        progress=int(payload.get("progress", 0)),
        recurrence=str(payload.get("recurrence", "One-Time (Temporary)")).strip(),
        group_id=group_id,
        series_key=payload.get("seriesKey") or None,
        series_title=payload.get("seriesTitle") or None,
        annual_year=annual_year,
        milestones=milestones,
        checklist=checklist,
        notes=str(payload.get("notes", "")),
        paperless=PaperlessLink.from_dict(payload.get("paperless")),
    )


class ScheduleHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer holding a reference to the SQLite repository."""

    allow_reuse_address = True

    def __init__(self, server_address: tuple[str, int], repo: ScheduleRepository) -> None:
        self.repo = repo
        super().__init__(server_address, ScheduleRequestHandler)


class ScheduleRequestHandler(BaseHTTPRequestHandler):
    """Routes static UI files and JSON REST endpoints for Project 233."""

    server: ScheduleHTTPServer

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        # Keep console output tidy unless an error occurs.
        if args and str(args[1]).startswith(("4", "5")):
            super().log_message(format, *args)

    def _send_json(self, data: Any, status: int = HTTPStatus.OK) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _send_bytes(
        self,
        body: bytes,
        content_type: str,
        status: int = HTTPStatus.OK,
        download_name: str | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if download_name:
            self.send_header("Content-Disposition", f'attachment; filename="{download_name}"')
        self.end_headers()
        self.wfile.write(body)

    def _read_json_body(self) -> dict[str, Any]:
        raw_len = self.headers.get("Content-Length", "0")
        try:
            length = int(raw_len)
        except ValueError as error:
            raise ValueError(f"Invalid Content-Length header: {raw_len!r}") from error
        if length <= 0:
            return {}
        if length > 2_000_000:
            raise ValueError("Request body exceeds the 2 MB safety limit.")
        raw = self.rfile.read(length)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise ValueError(f"Request body is not valid UTF-8 JSON: {error}") from error
        if not isinstance(parsed, dict):
            raise ValueError("Expected a JSON object in the request body.")
        return parsed

    def _serve_static_file(self, relative_name: str) -> None:
        static_root = STATIC_DIR.resolve()
        target = (static_root / relative_name).resolve()
        if not target.is_relative_to(static_root) or not target.is_file():
            self._send_json({"error": f"Static file '{relative_name}' not found."}, HTTPStatus.NOT_FOUND)
            return
        mime_type, _ = mimetypes.guess_type(target.name)
        content_type = f"{mime_type or 'application/octet-stream'}; charset=utf-8"
        self._send_bytes(target.read_bytes(), content_type)

    # --- GET ---

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = unquote(parsed.path)
        query = parse_qs(parsed.query)

        if path in ("/", "/index.html"):
            self._serve_static_file("index.html")
            return
        if path.startswith("/static/"):
            self._serve_static_file(path.removeprefix("/static/"))
            return
        if path == "/api/state":
            repo = self.server.repo
            self._send_json(
                {
                    "today": date.today().isoformat(),
                    "planYears": repo.get_plan_years(),
                    "displayStartYear": repo.get_display_start_year(),
                    "groups": [g.to_dict() for g in repo.list_groups()],
                    "items": [i.to_dict() for i in repo.list_items()],
                    "cards": [c.to_dict() for c in repo.list_cards()],
                    "history": [h.to_dict() for h in repo.list_renewal_history()],
                    "settings": self._build_settings_payload(),
                }
            )
            return
        if path == "/api/settings":
            self._send_json(self._build_settings_payload())
            return
        if path == "/api/obsidian/tasks":
            self._handle_obsidian_tasks(query)
            return
        if path == "/api/export/ics":
            self._handle_export_ics(query)
            return
        if path == "/api/backup/json":
            snapshot = self.server.repo.export_full_snapshot()
            body = json.dumps(snapshot, ensure_ascii=False, indent=2).encode("utf-8")
            filename = f"project_233_backup_{date.today().isoformat()}.json"
            self._send_bytes(body, "application/json; charset=utf-8", download_name=filename)
            return

        self._send_json({"error": f"Unknown endpoint: GET {path}"}, HTTPStatus.NOT_FOUND)

    def _build_settings_payload(self) -> dict[str, Any]:
        repo = self.server.repo
        configured = repo.get_setting("obsidian_vault_path", "")
        resolved, source = resolve_obsidian_vault_path(configured, PROJECT_ROOT)
        return {
            "obsidianVaultPath": configured,
            "resolvedVaultPath": str(resolved) if resolved else "",
            "vaultSource": source,
            "vaultExists": bool(resolved and resolved.is_dir()),
            "planYears": repo.get_plan_years(),
            "displayStartYear": repo.get_display_start_year(),
        }

    def _handle_obsidian_tasks(self, query: dict[str, list[str]]) -> None:
        project_id = (query.get("project_id", [""])[0] or "").strip()
        settings = self._build_settings_payload()
        if not project_id:
            self._send_json({"error": "Missing required query parameter 'project_id'."}, HTTPStatus.BAD_REQUEST)
            return
        if not settings["vaultExists"]:
            self._send_json(
                {
                    "projectId": project_id,
                    "vaultPath": settings["resolvedVaultPath"],
                    "vaultSource": settings["vaultSource"],
                    "vaultExists": False,
                    "tasks": [],
                }
            )
            return
        tasks = extract_project_tasks(Path(settings["resolvedVaultPath"]), project_id)
        self._send_json(
            {
                "projectId": project_id,
                "vaultPath": settings["resolvedVaultPath"],
                "vaultSource": settings["vaultSource"],
                "vaultExists": True,
                "tasks": [t.to_dict() for t in tasks],
            }
        )

    def _handle_export_ics(self, query: dict[str, list[str]]) -> None:
        repo = self.server.repo
        item_ids = query.get("item_id", [])
        if item_ids:
            item = repo.get_item(item_ids[0])
            if item is None:
                self._send_json({"error": f"Item '{item_ids[0]}' not found."}, HTTPStatus.NOT_FOUND)
                return
            ics_text = export_items_to_ics([item], cards=[])
            filename = default_ics_filename(f"233_{item.id}")
        else:
            ics_text = export_items_to_ics(repo.list_items(), cards=repo.list_cards())
            filename = default_ics_filename("project_233_schedule")
        self._send_bytes(
            ics_text.encode("utf-8"),
            "text/calendar; charset=utf-8",
            download_name=filename,
        )

    # --- POST ---

    def do_POST(self) -> None:
        path = unquote(urlparse(self.path).path)
        try:
            payload = self._read_json_body()
            if path == "/api/items":
                self._handle_create_item(payload)
                return
            if path.startswith("/api/items/") and path.endswith("/renew"):
                item_id = path.removeprefix("/api/items/").removesuffix("/renew").strip("/")
                self._handle_renew_item(item_id, payload)
                return
            if path == "/api/cards":
                self._handle_create_card(payload)
                return
            if path == "/api/settings/years":
                self._handle_add_plan_years(payload)
                return
            if path == "/api/backup/restore":
                self._handle_restore_backup(payload)
                return
            self._send_json({"error": f"Unknown endpoint: POST {path}"}, HTTPStatus.NOT_FOUND)
        except ValueError as error:
            self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except KeyError as error:
            self._send_json({"error": str(error)}, HTTPStatus.NOT_FOUND)

    def _handle_create_item(self, payload: dict[str, Any]) -> None:
        repo = self.server.repo
        item = _parse_item_payload(payload)
        if payload.get("createAnnualSeries"):
            created_list = repo.create_annual_series(item)
            if item.group_id:
                repo.update_group(item.group_id, visible=True)
            self._send_json(
                {"items": [i.to_dict() for i in created_list]},
                HTTPStatus.CREATED,
            )
            return
        created = repo.create_item(item)
        self._send_json({"item": created.to_dict()}, HTTPStatus.CREATED)

    def _handle_renew_item(self, item_id: str, payload: dict[str, Any]) -> None:
        raw_doc_id = payload.get("paperlessDocId")
        new_doc_id = int(raw_doc_id) if raw_doc_id not in (None, "") else None
        note = str(payload.get("note", "")).strip()
        completed_date = str(payload.get("completedDate", "")).strip() or None
        updated_item, history = self.server.repo.mark_renewed_and_roll(
            item_id=item_id,
            completed_date=completed_date,
            new_paperless_doc_id=new_doc_id,
            note=note,
        )
        self._send_json({"item": updated_item.to_dict(), "history": history.to_dict()})

    def _handle_add_plan_years(self, payload: dict[str, Any]) -> None:
        repo = self.server.repo
        raw_years = payload.get("years")
        if raw_years is not None:
            if not isinstance(raw_years, list):
                raise ValueError("'years' must be a list of integers (e.g., [2031]).")
            target_years = [int(y) for y in raw_years]
        else:
            count = int(payload.get("count", 1))
            if count < 1 or count > 20:
                raise ValueError("'count' must be between 1 and 20 years at a time.")
            next_year = max(repo.get_plan_years()) + 1
            target_years = list(range(next_year, next_year + count))

        result = repo.add_plan_years(target_years)
        self._send_json(
            {
                **result,
                "groups": [g.to_dict() for g in repo.list_groups()],
                "items": [i.to_dict() for i in repo.list_items()],
                "settings": self._build_settings_payload(),
            },
            HTTPStatus.CREATED,
        )

    def _handle_restore_backup(self, payload: dict[str, Any]) -> None:
        repo = self.server.repo
        summary = repo.import_full_snapshot(payload)
        self._send_json(
            {
                "restored": True,
                "summary": summary,
                "today": date.today().isoformat(),
                "planYears": repo.get_plan_years(),
                "displayStartYear": repo.get_display_start_year(),
                "groups": [g.to_dict() for g in repo.list_groups()],
                "items": [i.to_dict() for i in repo.list_items()],
                "cards": [c.to_dict() for c in repo.list_cards()],
                "history": [h.to_dict() for h in repo.list_renewal_history()],
                "settings": self._build_settings_payload(),
            }
        )

    def _handle_create_card(self, payload: dict[str, Any]) -> None:
        start_date = str(payload.get("date", payload.get("start_date", ""))).strip()
        end_date = str(payload.get("end", payload.get("end_date", start_date))).strip() or start_date
        card = HolidayCard(
            id="",
            card_type=str(payload.get("type", "holiday")).strip(),
            title=str(payload.get("title", "")).strip(),
            start_date=start_date,
            end_date=end_date,
            icon=str(payload.get("icon", "🗓️")).strip() or "🗓️",
            note=str(payload.get("note", "")).strip(),
        )
        created = self.server.repo.create_card(card)
        self._send_json({"card": created.to_dict()}, HTTPStatus.CREATED)

    # --- PUT ---

    def do_PUT(self) -> None:
        path = unquote(urlparse(self.path).path)
        try:
            payload = self._read_json_body()
            if path.startswith("/api/items/"):
                item_id = path.removeprefix("/api/items/").strip("/")
                item = _parse_item_payload(payload, item_id=item_id)
                if payload.get("applyToSeries"):
                    updated_list = self.server.repo.update_annual_series(item)
                    primary = next((x for x in updated_list if x.id == item_id), updated_list[0])
                    self._send_json(
                        {"item": primary.to_dict(), "items": [x.to_dict() for x in updated_list]}
                    )
                    return
                updated = self.server.repo.update_item(item)
                self._send_json({"item": updated.to_dict()})
                return
            if path.startswith("/api/cards/"):
                card_id = path.removeprefix("/api/cards/").strip("/")
                start_date = str(payload.get("date", payload.get("start_date", ""))).strip()
                end_date = str(payload.get("end", payload.get("end_date", start_date))).strip() or start_date
                card = HolidayCard(
                    id=card_id,
                    card_type=str(payload.get("type", "holiday")).strip(),
                    title=str(payload.get("title", "")).strip(),
                    start_date=start_date,
                    end_date=end_date,
                    icon=str(payload.get("icon", "🗓️")).strip() or "🗓️",
                    note=str(payload.get("note", "")).strip(),
                )
                updated_card = self.server.repo.update_card(card)
                self._send_json({"card": updated_card.to_dict()})
                return
            if path == "/api/settings":
                if "obsidianVaultPath" in payload:
                    vault_path = str(payload.get("obsidianVaultPath", "")).strip()
                    self.server.repo.set_setting("obsidian_vault_path", vault_path)
                if "displayStartYear" in payload and payload["displayStartYear"] not in (None, ""):
                    self.server.repo.set_display_start_year(int(payload["displayStartYear"]))
                self._send_json(self._build_settings_payload())
                return
            if path.startswith("/api/groups/"):
                group_id = path.removeprefix("/api/groups/").strip("/")
                updated_group = self.server.repo.update_group(
                    group_id=group_id,
                    name=payload.get("name"),
                    visible=payload.get("visible"),
                    active_years=payload.get("activeYears"),
                )
                self._send_json({"group": updated_group.to_dict()})
                return
            self._send_json({"error": f"Unknown endpoint: PUT {path}"}, HTTPStatus.NOT_FOUND)
        except ValueError as error:
            self._send_json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except KeyError as error:
            self._send_json({"error": str(error)}, HTTPStatus.NOT_FOUND)

    # --- DELETE ---

    def do_DELETE(self) -> None:
        path = unquote(urlparse(self.path).path)
        if path.startswith("/api/items/"):
            item_id = path.removeprefix("/api/items/").strip("/")
            deleted = self.server.repo.delete_item(item_id)
            if not deleted:
                self._send_json({"error": f"Item '{item_id}' not found."}, HTTPStatus.NOT_FOUND)
                return
            self._send_json({"deleted": True, "id": item_id})
            return
        if path.startswith("/api/cards/"):
            card_id = path.removeprefix("/api/cards/").strip("/")
            deleted = self.server.repo.delete_card(card_id)
            if not deleted:
                self._send_json({"error": f"Card '{card_id}' not found."}, HTTPStatus.NOT_FOUND)
                return
            self._send_json({"deleted": True, "id": card_id})
            return
        self._send_json({"error": f"Unknown endpoint: DELETE {path}"}, HTTPStatus.NOT_FOUND)


def create_server(
    db_path: Path = DEFAULT_DB_PATH,
    host: str = "127.0.0.1",
    port: int = 8233,
    seed_if_empty: bool = True,
) -> ScheduleHTTPServer:
    """Initialize SQLite repository and return a ready-to-serve HTTP server."""
    repo = ScheduleRepository(db_path)
    if seed_if_empty:
        repo.seed_sample_data_if_empty()
    return ScheduleHTTPServer((host, port), repo)


def main() -> None:
    parser = argparse.ArgumentParser(description="Project 233 — Local Visual Schedule Manager")
    parser.add_argument("--host", default="127.0.0.1", help="Host interface (default: 127.0.0.1)")
    parser.add_argument("--port", type=int, default=8233, help="Local port (default: 8233)")
    parser.add_argument("--db", type=Path, default=DEFAULT_DB_PATH, help="SQLite DB file path")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the web browser")
    args = parser.parse_args()

    server = create_server(db_path=args.db, host=args.host, port=args.port)
    url = f"http://{args.host}:{args.port}"
    print(f"Project 233 Schedule Manager running at {url}")
    print(f"Database: {args.db}")
    print("Press Ctrl+C to stop.")

    if not args.no_browser:
        webbrowser.open(url)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Project 233 server...")
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
