# Project D — System Architecture & Specification

## 1. Three Versions, One Shared Core
All three versions share a single Python `core/` engine and `.venv`:
1. **Version 1 — Core Browser App (`?mode=full`):** Full maintenance UI (Inbox/Live OCR, Side-by-Side Review, Store/Alias Manager, Archive/Export, Accounting Format Editor & Comparison, and Tab 5: Document OCR).
2. **Version 2 — Daily Operation Browser App (`?mode=simple`):** Same web app with admin/maintenance tabs hidden for fast daily use. Defaults to combined tax (`TAX_TOTAL`) rather than forcing 8%/10% splits.
3. **Version 3 — FileMaker 17 Runtime Adapter:** Thin `fm_bridge/` adapter reading FileMaker 17 Runtime's UTF-8 `.mer` exports and calling the exact same `core/` engine.

## 2. Confirmed Design Decisions
- **Tax Rates (Dynamic vs. Daily):**
  - Core engine reads tax rates dynamically from `export_profiles/*.json` so future government tax-rate changes require zero Python edits.
  - Daily Mode (`?mode=simple`) defaults to combined tax (`TAX_TOTAL`) where supported.
  - Retain deterministic tax deduplication (fixing Archive C's Fresco double-counting bug) and the hard sanity guardrail (`tax <= total * 10 // 110 + 1`).
- **Receipt Outputs vs. Non-Receipt Documents:**
  - **Receipts:** Keep existing format—EXIF-embedded `.jpg` + **2-page PDF** (receipt image on Page 1, extracted text block on Page 2). Do NOT generate `5_pdfSearchable` for receipts.
  - **Receipt Filename Convention & Path Safety (Confirmed 2026-12-22):**
    - Do **NOT** append Dr-account / Cr-account names to receipt filenames. Keep filenames short, stable, and 電子帳簿保存法-compliant with **Date + Amount + Store + Book** (e.g., `20260918_RCPT_00009567_Fresco_フレスコbis.jpg` / `.pdf`).
    - Dr/Cr accounts (for all 1–3 journal lines) live in SQLite / FileMaker, EXIF metadata, Page 2 of the PDF, and the exported accounting CSV.
    - Eliminate Project C's duplicate `4_jpgLongName_保存用` and `4_pdfLongName_保存用` folders (use one JPG save folder and one PDF save folder).
    - Enforce one shared `sanitize_and_cap_filename()` guardrail in `core/storage/` (stripping illegal Windows chars, capping stem length, and keeping full paths safely under Windows/FileMaker 17's 260-char `MAX_PATH` limit).
  - **Non-Receipt Documents:** Add **Tab 5 (Document OCR)** inside the same browser app to replace the standalone `OCR_Document` tool, outputting Raw OCR text + Transcript.
- **OCR & Matching Upgrades:**
  - Auto-detect loaded vision model via LM Studio `/api/v0/models`.
  - Apply EXIF orientation correction (`ImageOps.exif_transpose`) and resize long edge before VLM inference.
  - Scan full OCR transcript for `T\d{13}` invoice registration numbers and phone numbers before falling back to store name matching.
  - SHA-256 duplicate detection; move processed originals to `_done/` instead of immediate deletion.
- **Accounting Export Profiles (`export_profiles/*.json`):**
  - SQLite stores neutral receipt facts only.
  - Ship `wakuwaku_ranran.json` (43-column CP932/Shift-JIS), plus customizable templates for `yayoi.json` (弥生会計) and `moneyforward.json` (マネーフォワード).

## 3. Swappable Master Files (IMPLEMENTED 2026-12-25 — `FileMasterRepository`)
- **Both** `COA_Codes_xxxx.txt` (`COA_FILE_PATH`) **and** `StoreName_Code_Alias_xxxx.txt` (`STORE_ALIAS_FILE_PATH`) are swappable via `.env` / config with zero hardcoded filenames (e.g., swapping `FULL` vs. `CONCISE` COA lists or different store/alias lists per user/context).
- The old comma-separated numbers in Archive C's `StoreName_Code_Alias.txt` are retired; active files use `Code<TAB>Name` (plus `補助科目` keyed by `(parent_account_code, subaccount_code)`) and `StoreKey : [PatternID/COA] | Identifiers & Aliases`, skipping `>>>>> Ignore Start/End <<<<<` blocks.
- **Automated Lookalike Audit:** On master load/reload, run a deterministic Unicode check (`audit_kanji_katakana_lookalikes()`) to surface non-blocking UI/log reminders for confusable kanji/katakana (`一`/`ー`, `二`/`ニ`, `八`/`ハ`, `力`/`カ`, `口`/`ロ`, `工`/`エ`, `夕`/`タ`, `卜`/`ト`) and half-width katakana per `888_z   Japanese_OCR_Cautions.md`.
- **Ownership Rule:** These `.txt` files remain the Single Source of Truth for accounts and stores; SQLite stores receipt history only.

## 4. Review-Phase Alias Learning Loop
During human review (before clicking "Human Approved"):
- **Browser UI:** Highlight any misread store logo/text in the Raw OCR Transcript (e.g., `Valer®`, `valo` for Valor) and click `[+ Add as Alias]`.
- **Guardrails:**
  1. Block aliases shorter than 2–3 characters.
  2. Trim whitespace and prevent duplicates.
  3. Append directly to the active `StoreName_Code_Alias_xxxx.txt` and hot-reload in memory immediately without restarting the server.

## 5. FileMaker 17 Runtime Bridge (Version 3)
- **3-Table Design:** `店舗マスター` -> `仕訳パターンマスター` -> `仕訳パターン明細` (up to 3 lines per pattern).
- **Export Format:** UTF-8 Merge (`.mer`) from `仕訳パターン明細` (Python strips `TableName::` prefixes from headers).
- **Routing Columns:** `店舗ID`, `店舗名`, `検索キーワード`, `パターンID`, `パターン名称`, `標準フラグ`, `使用フラグ`, `行番号`, `行有効フラグ`.
- **24 Accounting Fields:** 20 static template fields + 4 dynamic rule slots (`借方金額ルール`, `借方消費税額ルール`, `貸方金額ルール`, `貸方消費税額ルール`).
- **`amount_rule` Slot Tokens:** `TOTAL`, `SUBTOTAL_EXCL_TAX`, `TAX_TOTAL`, `TAXABLE_10_NET`, `TAXABLE_10_GROSS`, `TAX_10`, `TAXABLE_8_NET`, `TAXABLE_8_GROSS`, `TAX_8`, `NON_TAXABLE`, `ZERO`.
- **Auto-Skip Rule:** If both debit and credit amount rules on a line resolve to `0`, omit that line from the exported accounting CSV.

## 6. Confirmed Folder Placement (Updated 2026-12-19)
- **Project D Root Folder:** `200 Antigravity Files/211_D/`
- **Codebase & FileMaker UI Root:** `200 Antigravity Files/211_D/Receipt_OCR_System/`
  - Contains `pyproject.toml`, `.env.example`, `.gitignore`, `.venv/`, `core/`, `web/`, `fm_bridge/`, `export_profiles/`, and the active FileMaker 17 UI files (`D_20261205レシート_OCR.fmp12`, `csvTitle.fmp12`).
  - All FileMaker `Send Event` `.bat` wrappers MUST quote paths safely because the parent folder name contains spaces (`200 Antigravity Files`).
- **Swappable Master Files:** Stay in `200 Antigravity Files/211_D/` (`COA_Codes_FULL.txt`, `COA_Codes_CONCISE.txt`, `StoreName_Code_Alias.txt`) and are referenced via relative `.env` paths (`../COA_Codes_FULL.txt`, `../StoreName_Code_Alias.txt`).
- **Samples & DDR Snapshots:** `200 Antigravity Files/211_D/samples/` holds CSV import samples, screenshots, and FileMaker DDR XML files (`D_20261205レシート_OCR_fmp12.xml`, `Summary.xml`). (Old `Receipt_OCR_FileMakerUI/` folder is retired.)
- **Legacy Reference Archives:** Stay untouched in `200 Antigravity Files/211_D/Archive/` (including `Archive/D_FileMaker_receipt_OCR/`).
- **Docs & Vault:** `GEMINI.md` at workspace root, `200 Antigravity Files/211_D/docs/architecture.md`, and flat `Obsidian Notes AI Agent project/` (Project D notes prefixed `211_D   `, reference notes `211_Dz   `; entry point `211_D   00___PYTHON_OCR_PROJECT_D.md`, ADRs named `211_D   ADR-NNN-*.md`).

## 7. Human-AI Documentation & Obsidian Synology Drive Junction
- **Workspace Junction Path:** `C:\Users\eenoh\Documents\VScode_workapace\Obsidian Notes AI Agent project`
- **Real Synology Drive Target:** `C:\Users\eenoh\SynologyDrive\009Folders\03_txt_NMB\Obsidian\Obsidian Notes AI Agent project`
- **Tracked Files inside Junction (flat, no `decisions/` subfolder):**
  - `211_D   00___PYTHON_OCR_PROJECT_D.md` — AI & Human onboarding hub.
  - `211_D   Active_Tasks.md` — Open tasks/bugs using Obsidian folded callouts (`[!todo]+ [ ]` / `[!bug]+ [ ]` when open, `[!done]- [x]` when closed), always stamped with author and date.
  - `211_D   ADR-NNN-short-title.md` — 1-page Architecture Decision Records (Context, Decision, Rejected Options, Consequences).
  - `211_D   CHANGELOG.md` — Chronological Added / Changed / Fixed log for cross-AI portability.
  - `211_D   Design and Feature Requests.md` & `211_D   Journal entry pattern.md` — Ongoing Human-AI Q&A and design specifications.
- **Sync & Git Hygiene:** All edits happen natively on Windows in place (never delete/recreate the junction folder or access via WSL2/Docker; check for `_Conflict` copies before editing). Exclude the junction folder in root `.gitignore` if the workspace uses Git, since Synology Drive handles versioning and sync.

## 8. Phase 2 Quality, Evaluation & External Live Data Standards
- **External Live Data (`APP_DATA_DIR` / `--data-dir`):**
  - Dev Mode defaults to `./data` inside `Receipt_OCR_System/` (dummy/sample data only).
  - Real/live receipts, SQLite DB, and `fm_exchange/` should point **outside** `VScode_workapace` (e.g., `C:\Users\eenoh\SynologyDrive\MyAppData\211_D`) by setting `APP_DATA_DIR` in local `.env` (already wired in `core/settings.py`, keeping backward compatibility with `DATA_DIR` and defaulting `FM_EXCHANGE_DIR` to `<APP_DATA_DIR>/fm_exchange`). Add a `--data-dir` CLI override when building the Phase 2 FastAPI launcher.
- **Local LLM Eval Harness (`eval/`):**
  - Maintain a fixed benchmark of **~20 anonymized/synthetic receipt images** + one **`expected.json` answer key** covering clean prints, faded thermal paper, skewed/dark photos, mixed `8%`/`10%` tax (`軽減税率`), `内税` with no printed tax amount (must return `tax_amount: null`), and unreadable dates (must return `date: null`).
  - Provide a single runner command (`python -m core.ocr.eval`) printing an objective scorecard: **Valid JSON**, **Exact Total Match**, **Null-Honesty** (no hallucinated unreadable fields), and **Avg Latency / receipt** before adopting any model, quantization (`Q4` vs `Q8`), or prompt change.
- **Lightweight Run Log (`core/ocr/run_log.py`):**
  - Append 1 privacy-safe JSONL metadata row per processed receipt (no receipt image or personal text): `timestamp`, `model`, `quantization`, `latency_ms`, `json_valid`, `tax_check_passed`, `store_matched_by`, `human_corrected`, `corrected_fields`.
  - Used to spot real-world failure patterns over time with ~30 lines of plain Python (no heavy MLOps stack).
