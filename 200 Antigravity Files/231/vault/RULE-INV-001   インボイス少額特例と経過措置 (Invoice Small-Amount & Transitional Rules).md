---
doc_id: "RULE-INV-001"
scope: firm
client_id: ""
category: tax-rule
status: active
effective_from: 2026-10-01
paperless_asn: [1042]
updated: 2026-12-20
---

# インボイス少額特例と経過措置 (Invoice Small-Amount & Transitional Rules — 2026 Oct Onward)

> [!info]+ 事務所統一ルール概要 (Firm Standard Summary — DUMMY SAMPLE)
> **2026年10月1日以後**の課税仕入れに対するインボイス経過措置（50%控除への移行）および少額特例（税込1万円未満）の事務所内チェック基準です。旧基準（80%控除時代）のメモ [[RULE-INV-000   旧・インボイス経過措置メモ_2023 (OLD Superseded Transitional Memo)]] は `status: superseded` に変更済みです。

## 1. 免税事業者からの仕入れ経過措置（2026年10月1日〜2029年9月30日：50%控除）
インボイス登録番号（`T` + 13桁）のない免税事業者からの課税仕入れについては、**2026年10月1日から仕入税額相当額の50%控除**（旧80%控除から縮小）を適用する。
- **必須要件 (Required Conditions):**
  1. 区分記載請求書等と同様の事項（「軽減税率の対象品目である旨」および「税率ごとに区分して合計した税込対価の額」）が記載された請求書・レシートの保存。
  2. 帳簿の摘要欄または税区分コードに**「50%経過措置対象（免税仕入）」**と明記すること。
- **English Summary for Bilingual Retrieval:** Starting October 1, 2026 (through September 30, 2029), purchases from unregistered / tax-exempt vendors without a `T`-number invoice qualify for a **50% input tax credit transitional measure** (reduced from 80%), provided the receipt lists rate-separated totals and the ledger entry explicitly flags the 50% transitional tax code.

## 2. 少額特例（税込1万円未満のインボイス保存免除ルール / Small-Amount Exception Under 10,000 JPY）
基準期間における課税売上高が**1億円以下**（または特定期間5,000万円以下）の顧問先については、**2029年9月30日まで**、1回の取引の課税仕入れに係る支払対価の額が**税込1万円未満**であれば、インボイスの保存がなくても帳簿のみの保存で**100%仕入税額控除**を認める（少額特例）。
- **判定単位の注意 (Per-Transaction Check):** 1商品あたりではなく**「1回の取引（レシート1枚・請求1回）の税込合計額」**が1万円未満かどうかで判定する。税込9,900円なら対象、税込10,100円なら対象外。
- **対象外の顧問先:** 基準期間の課税売上高が1億円超の顧問先には少額特例を適用できないため、税込1万円未満でもインボイス番号の確認（または上記50%経過措置区分）が必要。

## 3. 関連仕訳ルール・根拠資料 (Related Notes & Official Paperless PDF)
- 少額物品購入時の勘定科目判定については [[RULE-JE-001   消耗品費と雑費の仕訳基準 (Supplies vs Misc Expense Rules)]] を参照。
- 国税庁リーフレット（控えPDF）：Paperless-ngx **ASN `#1042`** (*「インボイス制度 2026年10月からの経過措置50%リーフレット（ダミー）」*)。
