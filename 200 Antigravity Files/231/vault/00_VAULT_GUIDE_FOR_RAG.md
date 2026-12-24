---
rag_index: false
---

# Welcome to the Project 231 RAG Source Vault

> [!info]+ How to Open & Use This Folder in Obsidian
> 1. In Obsidian, click **Manage Vaults** (bottom-left) -> **Open folder as vault** -> select:
>    `C:\Users\eenoh\Documents\VScode_workapace\200 Antigravity Files\231\vault`
> 2. Notice `rag_index: false` at the very top of this guide (and everything inside `_templates/`). Our Python indexer will automatically skip any note with `rag_index: false` so instructions and blank templates never pollute search answers!

---

## 1. The 4 Golden Habits for High-Accuracy RAG Notes

### Habit 1: Keep Files Flat with Clear Prefixes
Instead of deep nested folders, put a short ID/prefix before three spaces in the filename:
- `RULE-INV-001   Title.md` — Tax / Invoice rules (`scope: firm`)
- `RULE-JE-001   Title.md` — Journal entry patterns (`scope: firm`)
- `PROC-001   Title.md` — Office procedures / software guides (`scope: firm`)
- `CLIENT-C1042   Title.md` — Client-specific rules & exceptions (`scope: client`, `client_id: "C-1042"`)

### Habit 2: Fill Out the Top Properties (YAML Frontmatter)
Obsidian displays these as a clean form at the top of every note:
- **`scope`**: `firm` (safe for everyone) or `client` (locked to one `client_id`).
- **`client_id`**: Leave `""` for firm rules; set e.g. `"C-1042"` for client notes (matches Paperless-ngx Correspondent code).
- **`status`**:
  - `active` — Currently valid rule (searched by default).
  - `draft` — Work in progress (skipped by default).
  - `superseded` — Old rule kept for history (skipped by default so old tax rates never confuse the AI!).
- **`effective_from`**: Date (`YYYY-MM-DD`) when this rule took effect.
- **`paperless_asn`**: Optional list of Paperless-ngx Archive Serial Numbers (e.g. `[1042]`) linking this note to official PDFs.

### Habit 3: Make Every `##` Heading Specific & Self-Contained
Our Python chunker splits notes at `##` headings and callouts, and automatically attaches `[Note Title > Heading]` to each chunk.
- **Avoid:** `## 注意点 (Notes)` -> *"これは適用しない。" ("Do not apply this.")*
- **Prefer:** `## 税込1万円以上の取引における少額特例の除外ルール` -> *"税込1万円以上の課税仕入れには少額特例を適用せず、適格請求書（インボイス）の保存を必須とする。"*

### Habit 4: Never Delete Old Tax Rules — Mark Them `status: superseded`
Compare these two sample notes in this vault to see why:
- [[RULE-INV-001   インボイス少額特例と経過措置 (Invoice Small-Amount & Transitional Rules)]] (`status: active`)
- [[RULE-INV-000   旧・インボイス経過措置メモ_2023 (OLD Superseded Transitional Memo)]] (`status: superseded`)

---

## 2. Five Common RAG Traps to Avoid (Author & User Quick Checklist)

1. **No Unanswered `TODO` Questions Inside `status: active` Notes:** Open questions inside an active note look just like user questions and can outrank real answers. Keep unfinished notes as `status: draft` until decided.
2. **Never Leave Two Conflicting Rules Both Marked `status: active`:** Flip replaced rules to `status: superseded` right away.
3. **Select the Client Scope Dropdown First (`Firm Rules Only` vs `Client C-XXXX`):** Never rely on typing a client name in chat alone for isolation.
4. **Do NOT Use RAG Chat to "List All" or "Count" Across the Entire Database:** RAG Q&A reads the Top 5 excerpts (not all 500 records). Use the Metadata Table / Filter View for *"list all March fiscal-year clients"* or counting queries.
5. **Always Do the 5-Second Check:** Confirm every AI sentence has a `[1]`, `[2]` badge and glance at the raw source quote + heading breadcrumb underneath before acting.

---

## 3. Sample Notes Included in This Starter Vault

1. [[RULE-INV-001   インボイス少額特例と経過措置 (Invoice Small-Amount & Transitional Rules)]] — Active bilingual firm tax rule linking to another note and Paperless ASN `#1042`.
2. [[RULE-INV-000   旧・インボイス経過措置メモ_2023 (OLD Superseded Transitional Memo)]] — Superseded 2023 memo demonstrating how outdated rules stay safely archived without polluting 2026 answers.
3. [[RULE-JE-001   消耗品費と雑費の仕訳基準 (Supplies vs Misc Expense Rules)]] — Firm journal entry rule with exact COA codes (`731`, `759`) showing why Keyword + Vector hybrid search matters.
4. [[CLIENT-C1042   株式会社サンプル商事_顧問先個別ルール (Sample Trading Co Client Memo)]] — Confidential client-specific rule (`scope: client`, `client_id: "C-1042"`) demonstrating hard multi-client isolation.

---
---

# 【日本語版】Project 231 RAGソース用 Obsidian Vault ガイド

> [!info]+ このフォルダを Obsidian で開く方法
> 1. Obsidian左下の **保管庫を管理（Manage Vaults）** → **フォルダを保管庫として開く（Open folder as vault）** から以下を選択します：
>    `C:\Users\eenoh\Documents\VScode_workapace\200 Antigravity Files\231\vault`
> 2. このガイド（および `_templates/` 内のテンプレート）の先頭には `rag_index: false` が設定されています。Pythonインデクサーは `rag_index: false` のノートを自動的にスキップするため、説明書きや空のテンプレートがAI回答に混ざることはありません。

---

## 1. 高精度なRAGノートを作る「4つの基本習慣」

### 習慣 1：深いフォルダ階層を作らず「プレフィックス＋半角スペース3つ」でフラットに並べる
- `RULE-INV-001   タイトル.md` — 税務・インボイス関連ルール（`scope: firm`）
- `RULE-JE-001   タイトル.md` — 仕訳・勘定科目基準（`scope: firm`）
- `PROC-001   タイトル.md` — 所内手続き・ソフト操作手順（`scope: firm`）
- `CLIENT-C1042   タイトル.md` — 顧問先別の個別ルール・例外（`scope: client`, `client_id: "C-1042"`）

### 習慣 2：ノート先頭のプロパティ（YAMLフロントマター）を入力する
- **`scope`**: `firm`（事務所共通ルール）または `client`（特定顧問先のみに隔離）。
- **`client_id`**: 共通ルールは空欄 `""`、顧問先ノートは `"C-1042"` のように入力（Paperless-ngxの対応先コードと統一）。
- **`status`**:
  - `active` — 現在有効なルール（通常の検索対象）。
  - `draft` — 作成途中・未確定（検索から除外）。
  - `superseded` — 法改正等で廃止された旧ルール（履歴として残しつつ検索から除外し、旧税率の誤回答を防止）。
- **`effective_from`**: 適用開始日（`YYYY-MM-DD`）。
- **`paperless_asn`**: 根拠となる Paperless-ngx の文書番号リスト（例：`[1042]`）。

### 習慣 3：すべての `##` 見出しを「具体的で単独でも意味が通る表現」にする
Pythonインデクサーは `##` 見出しやコールアウト単位で文章を分割し、各チャンクに `[ノート名 > 見出し]` を自動付与します。
- **避ける例：** `## 注意点` → *「これは適用しない。」*
- **推奨する例：** `## 税込1万円以上の取引における少額特例の除外ルール` → *「税込1万円以上の課税仕入れには少額特例を適用せず、適格請求書（インボイス）の保存を必須とする。」*

### 習慣 4：古い税務ルールは削除せず `status: superseded` にする
このVault内の以下2つのサンプルノートを見比べると仕組みがすぐ分かります：
- [[RULE-INV-001   インボイス少額特例と経過措置 (Invoice Small-Amount & Transitional Rules)]]（`status: active` ＝ 現行50%ルール）
- [[RULE-INV-000   旧・インボイス経過措置メモ_2023 (OLD Superseded Transitional Memo)]]（`status: superseded` ＝ 旧80%ルール・自動除外）

---

## 2. 失敗を防ぐ「5つのチェックポイント」（作成者・利用者共通）

1. **`status: active` のノート内に未解決の `TODO` 疑問文を残さない：** 疑問文は質問と誤マッチしやすいため、確定するまでは `status: draft` にしておきます。
2. **矛盾する新旧ルールを両方 `status: active` にしない：** 旧ルールは直ちに `status: superseded` に変更します。
3. **質問前に必ず顧問先スコープを選択する（`事務所共通のみ` vs `顧問先 C-XXXX`）：** チャット欄の社名入力だけに頼らず、画面のドロップダウンでSQL隔離を効かせます。
4. **「すべて列挙して」「何件あるか数えて」にRAGチャットを使わない：** RAGは上位5件の抜粋を読む仕組みのため、全件一覧や件数集計には **メタデータ一覧・フィルタ画面** を使います。
5. **実務判断前の5秒チェック：** AI回答の引用番号（`[1]`, `[2]`）と、すぐ下に表示される原文抜粋カード・見出し条件を必ず確認します。
