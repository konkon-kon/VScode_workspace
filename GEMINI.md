# Workspace AI Guardrails (`VScode_workapace`)

## 1. Workspace Map & Project Routing
This workspace hosts multiple numbered projects sharing one live Obsidian vault. Check which project ID the user is working on and read only that project's hub/spec:

| Prefix / ID | Code / Files Folder | Obsidian Hub / Notes | Scope |
| --- | --- | --- | --- |
| **`888`** | Workspace root | `888   000_WORKSPACE_HUB.md`, `888   Design and Feature Requests.md` | Cross-project admin & workflow |
| **`211_D`** | `200 Antigravity Files/211_D/` | `211_D   000_PYTHON_OCR_PROJECT_D.md` (`211_Dz   *` = reference) | Project D: Receipt AI-OCR & Accounting |
| **`231`** | `200 Antigravity Files/231/` | `231   000_RAG_SYSTEM_OBSIDIAN.md`, `231   Design and Feature Requests.md` (`231_z   *` = reference) | Local 16GB-VRAM Accounting RAG (Obsidian + Paperless-ngx) |
| **`233`** | `200 Antigravity Files/233/` | `233   000_VISUAL_EVENT_MANAGER.md`, `233   Design and Feature Requests.md` (`233_z   *` = reference) | Visual Schedule & Recurring Event Manager (Browser App + Future Paperless-ngx Sync) |
| **`234`** | `200 Antigravity Files/234/` | `234   000_LAND_CROP_PLANNER.md`, `234   Design and Feature Requests.md` (`234_z   *` = reference) | Agricultural Land Use & Crop Planner (Crop Rotation, Field Work Log & Plan-vs-Actual Timeline) |
| **`285`** | `200 Antigravity Files/285/` | `285   000_STUDY_HUB.md` (`285   01`–`08`) | Visual Study & Learning Materials + Anki |
| **`100`** | `100 VScode Files/` | Linked from `285   05_Python_Basics.md` | Personal VS Code / Python practice scripts |

*(Leave the root folder spelling `VScode_workapace` and root scratch files like `タイトルなし.txt` untouched.)*

## 2. Obsidian Notes Storage Rule (Windows Directory Junction + Synology Drive)
- **Live Synced Junction:** `C:\Users\eenoh\Documents\VScode_workapace\Obsidian Notes AI Agent project` is a Windows Directory Junction (`mklink /J`) pointing directly to the real Synology Drive folder `C:\Users\eenoh\SynologyDrive\009Folders\03_txt_NMB\Obsidian\Obsidian Notes AI Agent project`. Every change here immediately syncs to the user's Obsidian vault and other devices.
- **Never Delete, Move, or Recreate the Folder:** Do NOT delete, rename, move, or run recursive cleanup commands (e.g., `rmdir /s`, `Remove-Item -Recurse`, `shutil.rmtree`) on this folder or its subdirectories—that can propagate deletions through Synology Drive and wipe real notes. If the link ever needs removing, ask the user to run `rmdir` (without `/s`) manually.
- **Safe Editing Practices:**
  - Edit individual `.md` files in place (UTF-8) instead of deleting and recreating them.
  - Re-read a file immediately before editing in case the user modified it in Obsidian.
  - Update only the relevant section or callout rather than rewriting unrelated content (respect any block marked "do not alter").
  - Access this path natively from Windows only—do NOT mount or edit it through WSL2 or Docker.
  - Note filenames use **3 spaces** after the ID prefix (e.g., `285   000_STUDY_HUB.md`); match exact spacing in `[[Wikilinks]]`.
- **Synology Drive Conflict Files:** Before editing any note, check for conflict copies (typically containing `_Conflict` or a device-name/timestamp suffix in the filename). NEVER delete, overwrite, or auto-merge conflict files—pause and report both filenames plus a brief summary of differences so the user can merge them safely.

## 3. Human-First Engineering Standards (Workspace-Wide)
All projects are maintained by a non-programmer. Prioritize human readability and safe debugging over cleverness or premature optimization.

### Deterministic-First Rule (Python vs. Local LLM)
- **Default to deterministic code:** Always use pure Python, SQL, regex, or external config/lookup tables (loaded via clean interfaces, never hardcoded) instead of an LLM whenever a task has fixed rules, math, file routing, formatting, or standardized mappings.
- **Restrict LLMs to unstructured ambiguity:** Use a local LLM *only* where deterministic code is brittle (such as reading inconsistent visual layouts, raw OCR extraction, or classifying genuinely new/ambiguous items).
- **Mandatory pre-coding check:** Before implementing any new feature or pipeline step, explicitly list:
  1. Which steps will be pure Python / config-driven.
  2. Which steps require an LLM, and *why* plain code is not enough.
- **No LLM math or guessing:** Never use an LLM to calculate totals, verify taxes, or invent standardized names. Extract raw values into typed models (`dataclasses` / `Pydantic`) with `null`/`None` fallbacks when uncertain, and handle all validation, arithmetic, and normalization deterministically.

### Code Style (Micro)
- **Write boring, explicit Python:** Prefer plain `if/else` and simple loops over dense one-liners or metaprogramming.
- **Flat control flow:** Use early returns (guard clauses) at the top of functions; avoid deep nesting.
- **Small, single-purpose functions:** Fit comfortably on one screen. If a function needs "Step 1 / Step 2" comments, split it.
- **Name by intent:** Use descriptive names (`calculate_tax()`, `is_valid_receipt`), never cryptic abbreviations (`proc`, `d`, `u`).
- **Comment the *why*, not the *what*:** Explain non-obvious accounting quirks or workarounds only.

### Architecture (Macro)
- **Feature-first folders:** Organize by domain (`core/ocr/`, `core/matching/`, `core/export/`), not technical layers (`utils/`, `models/`).
- **Explicit boundaries:** Define `__all__` in each module's `__init__.py`; never import private internals across features.
- **Typed data at boundaries:** Use `dataclasses` or `Pydantic` models between modules—never pass raw mystery dicts.
- **Linear data flow:** Input -> transform -> return. No hidden global state or surprise side effects.
- **Rule of Three:** Do not build generic abstractions until a pattern repeats 3+ times.

### Quality, Errors & Docs
- **Single config:** Keep dependencies, `Ruff`, `Pyright`, and `pytest` settings in `pyproject.toml`.
- **Colocated tests:** Put `test_<feature>.py` inside each feature folder with descriptive test names.
- **Actionable errors:** State **what failed**, **why**, and **which file/input caused it**.
- **Japanese OCR Lookalike Guardrail:** For any OCR/Japanese master list, run a deterministic Unicode check for visually confusable kanji/katakana (`一`/`ー`, `二`/`ニ`, `八`/`ハ`, `力`/`カ`, `口`/`ロ`, `工`/`エ`, `夕`/`タ`, `卜`/`ト`) and half-width katakana so canonical keys stay clean while OCR misreads live only in aliases (see `888_z   Japanese_OCR_Cautions.md`).
- **External Live Data Wiring (`APP_DATA_DIR` / `--data-dir`):** Every local app defaults dev dummy data to `./data/` inside `VScode_workapace` and supports `--data-dir` / `APP_DATA_DIR` (env or Git-ignored `.env`) so real personal/client databases stay outside `VScode_workapace`.
- **Build Diary Logging:** After shipping any code change, wiring update, or architecture milestone, add a dated newest-at-top entry to that project's Build Diary (`211_D   Build_Log.md` / `211_D   CHANGELOG.md`, `231   Build_Log.md`, `233   Build_Log.md`, or `234   Build_Log.md`).

## 4. Project `211_D` Non-Negotiable Constraints (Applies When Working on `211_D`)
- **FileMaker Pro 17 Runtime Compatibility (Version 3):**
  - NEVER use ODBC / External SQL Sources (ESS), FileMaker Data API, `Save Records as PDF`, or `Write to Data File` (FM 18+).
  - Data exchange with FileMaker 17 Runtime MUST use UTF-8 Merge (`.mer`) / CSV files, `Send Event`, and `Insert from URL` with a timeout + `error.txt` check.
- **Single Shared Python Core:**
  - Build ONE shared `core/` Python package inside `200 Antigravity Files/211_D/Receipt_OCR_System/`.
  - Version 1 (Full Browser App) and Version 2 (Simplified Daily Mode) MUST be the **same web app** toggled by a mode switch (`?mode=full` vs `?mode=simple`), NOT two separate codebases.
  - Version 3 (FileMaker 17 Runtime) MUST act as a thin adapter calling the same `core/` package.
- **Swappable Master Config Files (Finalized 2026-12-25):**
  - Both `COA_Codes_xxxx.txt` (`COA_FILE_PATH`) and `StoreName_Code_Alias_xxxx.txt` (`STORE_ALIAS_FILE_PATH`) are loaded via `FileMasterRepository` in `core/masters/` (with automated `audit_kanji_katakana_lookalikes()` checks). Never hardcode master filenames or bypass `MasterRepository`.
- **No Hardcoded Accounting Rules:**
  - Never bury accounting software rules, column orders, or tax rates (`10%`, `8%`) inside Python code. All accounting output rules live in `export_profiles/*.json`.
- **Architecture & Obsidian Tracking (`211_D`):** Spec lives at `200 Antigravity Files/211_D/docs/architecture.md`. Log major decisions as `211_D   ADR-NNN-short-title.md` and update `211_D   Active_Tasks.md` and `211_D   CHANGELOG.md` as tasks complete.
