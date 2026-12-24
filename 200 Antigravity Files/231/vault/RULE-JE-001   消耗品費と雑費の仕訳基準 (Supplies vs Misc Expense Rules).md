---
doc_id: "RULE-JE-001"
scope: firm
client_id: ""
category: journal-pattern
status: active
effective_from: 2026-01-01
paperless_asn: []
updated: 2026-12-20
---

# 消耗品費と雑費の仕訳基準 (Supplies vs Misc Expense Rules — COA Codes 731 & 759)

> [!info]+ なぜこのノートがRAGのテストに重要か (Why This Dummy Note Matters for Hybrid Search)
> ベクトル検索（Vector Search）単体では勘定科目コード `731` と `759` の違いが曖昧になりますが、**キーワード検索（SQLite FTS5）＋ベクトル検索のハイブリッド**を使うことで、科目コード検索（`"731"`）でも意味検索（`"office supplies vs miscellaneous"`）でも正確にヒットします。

## 1. 消耗品費（科目コード `731` / Account Code `731` Supplies Expense）の基準
取得価額が**10万円未満**（青色申告の中小企業者等の少額減価償却資産の特例を使う場合は**30万円未満**）、または使用可能期間が1年未満の事務用品・日用品・小型備品は、原則として **消耗品費（コード `731`）** で処理する。
- **具体例 (Examples):** コピー用紙、文房具、USBメモリ、マウス、電球、清掃用品、梱包材。
- **10万円以上30万円未満の注意:** 税込（または税抜経理なら税抜）10万円以上30万円未満のパソコン等を一括経費化する場合は、単なる消耗品費ではなく決算時に「少額減価償却資産の取得価額に関する明細書」の添付が必要。

## 2. 雑費（科目コード `759` / Account Code `759` Miscellaneous Expense）を原則禁止とする事務所ルール
当事務所では決算書および月次試算表の明瞭性を保つため、**雑費（コード `759`）の安易な使用を原則禁止**とする。
- **使える例外ケース (Rare Allowed Exceptions):** 年に1回程度しか発生せず、かつ金額が**税込3,000円未満**で、他のどの勘定科目（消耗品費 `731`、支払手数料 `742`、諸会費 `752`）にも当てはまらない一時的支出のみ雑費 `759` を認める。
- **English Rule Summary:** Avoid using Miscellaneous Expense (`759`) whenever possible. Use Supplies Expense (`731`) for physical office/store items under 100,000 JPY, Payment Fees (`742`) for bank/issuance fees, and Membership Dues (`752`) for association fees. Reserve `759` strictly for non-recurring minor charges under 3,000 JPY tax-included.

## 3. 関連インボイス確認ルール (Invoice Cross-Check)
- レシート1枚の税込合計額が1万円未満か1万円以上かによるインボイス番号チェック基準は [[RULE-INV-001   インボイス少額特例と経過措置 (Invoice Small-Amount & Transitional Rules)]] を参照。
