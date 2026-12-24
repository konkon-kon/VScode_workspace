---
doc_id: "CLIENT-C1042-001"
scope: client
client_id: "C-1042"
client_name: "株式会社サンプル商事 (Sample Trading Co., Ltd.)"
category: client-memo
status: active
effective_from: 2026-04-01
paperless_asn: [2088]
updated: 2026-12-20
---

# 株式会社サンプル商事 — 顧問先個別ルール (Sample Trading Co. Client-Specific Rules)

> [!warning]+ 顧問先隔離テスト用ダミーデータ (`scope: client` / `client_id: "C-1042"`)
> このノートは **`client_id: "C-1042"`** 専用です。
> RAG画面で「事務所共通ルールのみ」または「別の顧問先（例：`C-1099`）」を選択しているときは、**SQLフィルタにより検索対象から完全に除外**されます（他社の契約内容や特例状況が絶対に混ざらない設計）。

## 1. 顧問先基本プロファイル・少額特例の適用可否 (`C-1042`)
- **顧問先名:** 株式会社サンプル商事（コード：`C-1042`）
- **決算月:** 3月決算（税抜経理方式 / Tax-Excluded Accounting）
- **消費税区分および少額特例:** 基準期間の課税売上高が **2億4,000万円（1億円超）** のため、[[RULE-INV-001   インボイス少額特例と経過措置 (Invoice Small-Amount & Transitional Rules)]] の**少額特例（税込1万円未満のインボイス保存免除）は適用不可**。
- **実務上の必須チェック:** 株式会社サンプル商事（`C-1042`）では、**税込1万円未満のタクシー代・駐車場代・カフェ領収書であっても必ずインボイス登録番号（または公共交通機関特例・自販機特例の対象か）を確認**すること！

## 2. 本社倉庫リース契約の個別処理ルール（Paperless ASN `#2088`）
毎月27日に「〇〇リース株式会社」より口座振替される月額 **165,000円（税込・10%）** は、2021年締結の旧契約（インボイス経過措置の確認済）ではなく、2026年4月更新の新倉庫賃貸借契約に基づく **地代家賃（課税10%・インボイス登録番号 `T9000012345678` 確認済）** として計上する。
- **English Summary (`C-1042` Only):** Because Sample Trading Co. (`C-1042`) has taxable sales over 100M JPY (240M JPY), the under-10,000 JPY invoice small-amount exception **does NOT apply**—every receipt requires a valid `T`-number or specific statutory exception. Monthly 165,000 JPY withdrawal on the 27th is warehouse rent (10% taxable, verified invoice `T9000012345678`), backed by lease PDF in Paperless-ngx **ASN `#2088`**.
