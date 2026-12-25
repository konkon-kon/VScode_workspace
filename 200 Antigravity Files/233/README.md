# Project `233` — Visual Schedule & Recurring Event Manager

Local offline-first browser app for visually managing schedules, contract terms, long-cycle renewals, project timelines, and annual document submissions (**再生協議会** + 2 customizable groups), backed by SQLite with Day-1 **Paperless-ngx** metadata columns ready for Phase 2.

## Quick Start (Zero Dependencies Needed!)
- **Option 1 (1-Click Windows):** Double-click `start_app.bat` — starts the local server and opens `http://127.0.0.1:8233` in your browser.
- **Option 2 (Terminal):**
  ```powershell
  cd "200 Antigravity Files\233"
  python -m web.server --port 8233
  ```
- **Dev vs. Real Live Data (`--data-dir` / `APP_DATA_DIR`):**
  - Default (Dev Mode) stores dummy data at `./data/schedule.db`.
  - For real personal schedules kept **outside** `VScode_workapace` (and outside Cloud AI / Git), pass `--data-dir`:
    ```powershell
    start_app.bat --data-dir "C:\Users\eenoh\SynologyDrive\MyAppData\233"
    ```
    Or copy `.env.example` → `.env` (Git-ignored) and set `APP_DATA_DIR=...`.
  - Priority order: `--db` > `--data-dir` > env `APP_DATA_DIR` > `.env` `APP_DATA_DIR` > `./data/schedule.db`.
- **Run Tests:**
  ```powershell
  cd "200 Antigravity Files\233"
  python -m pytest -v
  ```

## Everyday UI Tips
- **Annual Doc Plot Groups:** Click any group name box or **`✎`** to rename inline, check its leftmost box to show/hide the group, toggle individual year checkboxes, or click **`+ Doc`** on that row to add a new multi-year submitting document (all changes auto-save to SQLite).
- **Direct Chart Editing:** Click the far-left title cell of any Gantt row to open the **Edit** window; drag the white edge handle on any striped amber Notice Window to resize it; drag any **`◆`** Milestone diamond left/right to reschedule.
- **Settings (`⚙ Settings`):** Extend Annual Doc Plot Years beyond 2030, manage **Holidays & Birthdays**, **Backup / Restore `.json`** (automatically saves a safety snapshot before restoring), and configure the portable read-only **Obsidian Vault** path.

## Obsidian Docs (Source of Truth)
- Start Here & Roadmap: `Obsidian Notes AI Agent project/233   00___VISUAL_EVENT_MANAGER.md`
- Design & Feature Requests: `Obsidian Notes AI Agent project/233   Design and Feature Requests.md`

## Folder Structure (Feature-First, Human-First)
```text
200 Antigravity Files/233/
├── pyproject.toml         # Single config (Ruff, Pyright, pytest)
├── start_app.bat          # 1-click Windows launcher
├── README.md
├── docs/
│   └── ui_mockups.html    # Approved standalone UI prototype
├── core/
│   ├── schedule/          # Typed models, countdown/auto-roll logic, SQLite repository + tests
│   ├── obsidian/          # Read-only Obsidian unfinished prioritized task extractor + tests
│   └── export/            # RFC 5545 .ics calendar exporter + tests
├── web/
│   ├── server.py          # Zero-dependency local HTTP + JSON API server + tests
│   └── static/            # Offline-ready 5-view English browser UI (HTML/CSS/JS)
└── data/
    └── schedule.db        # Auto-created local SQLite database (ignored by Git)
```
