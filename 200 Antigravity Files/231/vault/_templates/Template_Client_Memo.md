---
rag_index: false
doc_id: "CLIENT-CXXX-001"
scope: client
client_id: "C-0000"
client_name: "(Client Name)"
category: client-memo
status: draft
effective_from: 2026-01-01
paperless_asn: []
updated: 2026-12-20
---

# (Client Name) — 顧問先個別ルール (Client-Specific Accounting Rules)

> [!warning]+ 顧問先限定データ / Client-Isolated Record (`client_id`)
> Remember to delete `rag_index: false`, set the exact `client_id` (e.g. `"C-1042"`), and change `status` to `active` when ready. This note will ONLY be retrieved when `client_id` is selected in the RAG UI.

## 1. 基本情報・決算月 (Fiscal Year & Tax Filing Method)
- 決算月 (Fiscal Year-End):
- 消費税区分 (Consumption Tax Method): 原則課税 / 簡易課税 / 免税

## 2. 固有の仕訳・経理ルール (Client-Specific Journal Rules)
(Describe client-specific recurring entries, bank accounts, or special treatments.)

## 3. 契約書・届出書リンク (Paperless-ngx Documents)
- Paperless-ngx ASN: `#`
