# Project 231 — Local Accounting-Grade RAG System (Planning Blueprint)

> **Purpose of this document:** A plain-English reference you can read at your own pace. It explains **how all parts fit together**, **why each piece exists**, and **how Obsidian + Paperless-ngx stay 100% private on a 16GB VRAM system**.

---

## 1. Big-Picture Diagram (100% Local On-Premise)

```mermaid
flowchart LR
    subgraph Sources["1. Knowledge Sources (Human-Owned)"]
        OBS["Obsidian Vault (JP / EN)\nCurated Firm Rules & Memos\n200 Antigravity Files/231/vault/"]
        PLX["Paperless-ngx (Phase 2)\nOfficial PDFs, Tax Notices, Contracts\n(Already OCR'd via REST API)"]
    end

    subgraph Engine["2. Shared Python Core (Local Disk & CPU/GPU)"]
        ING["Ingesters\n- Markdown Heading/Callout Chunker\n- Paperless Paragraph Chunker"]
        DB[("Local SQLite Index\n200 Antigravity Files/231/data/\n- Metadata (scope, client_id, status)\n- FTS5 Trigram Keywords (JP/EN)\n- Vectors (bge-m3)")]
        RERANK["Local Reranker\nbge-reranker-v2-m3 (~1.2 GB VRAM)\nPicks true Top 5 from Top 25"]
    end

    subgraph Answer["3. Local LLM & User Interfaces"]
        LLM["Local 8B-14B LLM\nOllama / llama.cpp (~10-11.5 GB VRAM)\n'Cite-or-Refuse' Mode"]
        WEB["Office Browser Web UI\n- Client Scope Selector\n- AI Answer + Exact Source Quotes\n- Clickable Obsidian & Paperless Links"]
    end

    OBS --> ING
    PLX -.->|"Phase 2 REST API"| ING
    ING --> DB
    DB -->|"1. SQL Filter + Hybrid Top 25"| RERANK
    RERANK -->|"2. Best 5 Chunks"| LLM
    RERANK -->|"Exact Quotes & Links"| WEB
    LLM -->|"Cited Summary"| WEB
```

---

## 2. Why Every Step Exists (In Plain English)

### Step A — Hard SQL Metadata Filter (Runs *Before* Any AI Search)
Before searching words or vectors, SQLite filters by exact rules:
1. **Client Isolation (`scope` & `client_id`):**
   - If the user selects **"Firm Rules Only"**, SQLite searches *only* `scope = 'firm'`. Zero client records can ever appear.
   - If the user selects **"Client C-1042 (株式会社サンプル商事)"**, SQLite searches `scope = 'firm' OR client_id = 'C-1042'`. **Client C-1043's documents are mathematically impossible to leak.**
2. **Active vs. Superseded (`status`):**
   - By default, `status = 'superseded'` (old tax rules) and `rag_index = false` (templates/guides) are excluded unless the user explicitly checks *"Include historical/superseded rules"*.

### Step B — Hybrid Search: Keywords + Vectors Together (Grabs Top 25)
| Search Type | Technology | What It Catches Best | What It Misses Alone |
| :--- | :--- | :--- | :--- |
| **Keyword Search** | SQLite FTS5 (`trigram` tokenizer for Japanese + English) | Exact account codes (`731`), invoice numbers (`T1234...`), client codes (`C-1042`), exact legal phrases (`少額特例`). | Fails when the user asks with different phrasing or asks in English about a Japanese note. |
| **Vector Search** | Local `BAAI/bge-m3` (~1.2 GB VRAM) | Meaning & intent across synonyms and across **Japanese <-> English** (*"small amount invoice exception"* matches `少額特例`). | Blurs exact numbers/codes together; treats `"always"` and `"never"` as almost identical topics. |

Combining both (via Reciprocal Rank Fusion) gives the Top 25 candidates without missing exact codes *or* concepts.

### Step C — Local Reranker (Narrows Top 25 down to Best 5)
A small local cross-encoder model (`bge-reranker-v2-m3`, ~1.2 GB VRAM) reads your exact question side-by-side with each of the 25 candidate chunks and scores how directly each chunk answers the question.
- **Why this matters for 16GB local setups:** Feeding 25 noisy chunks to a local 14B LLM confuses it. Feeding only the **5 cleanest, reranked chunks** makes a local 14B LLM perform dramatically closer to a big cloud model.

### Step D — "Cite-or-Refuse" Local LLM + Raw Snippets UI
- The Web UI always shows **two things together**:
  1. **AI Summary** (strictly required to cite `[1]`, `[2]` from the 5 chunks, or state *"該当する規定・資料が見つかりませんでした / No matching rule found"*).
  2. **Original Source Cards** underneath showing the exact untouched text from Obsidian / Paperless-ngx plus a one-click link to open the note or PDF.

---

## 3. Hardware Sizing Cheat Sheet (For Accounting Firm Deployments)

- **Key rule:** Having 50,000+ PDFs in Paperless-ngx uses **SSD disk space + normal system RAM**, **NOT GPU VRAM**.
- **Single-Server LAN Model:** Staff desk PCs only need a web browser. Only the central office RAG box needs the GPU.

| Office Scenario | Recommended GPU VRAM | System RAM | Why |
| :--- | :--- | :--- | :--- |
| **Solo / Small Firm (1–5 staff, 1 query at a time)** | **16 GB VRAM** *(e.g. RTX 5060 Ti 16GB / RTX 4060 Ti 16GB)* | 32 GB RAM | Runs `bge-m3` (1.2 GB) + Reranker (1.2 GB) + 8B–14B Q4 LLM (~10.5 GB) comfortably inside ~13 GB VRAM. |
| **Mid-Size Firm (5–20 staff, concurrent queries or larger 32B LLM)** | **24 GB – 32 GB+ VRAM** *(e.g. RTX 3090/4090/5090 or Mac Studio Unified Memory)* | 64 GB RAM | Allows either a stronger 32B Japanese/English model or queuing/parallel requests smoothly. |

---

## 4. Folder Layout Inside `200 Antigravity Files/231/`

```text
200 Antigravity Files/231/
├── docs/
│   └── architecture_blueprint.md   <-- This blueprint
├── vault/                          <-- Open THIS folder as an Obsidian Vault!
│   ├── 00_VAULT_GUIDE_FOR_RAG.md   <-- Human guide (excluded from RAG via rag_index: false)
│   ├── _templates/                 <-- Ready-to-copy note templates (excluded from RAG)
│   └── *.md                        <-- Flat, prefixed JP/EN knowledge notes
├── data/                           <-- (Created in Phase 1) Disposable SQLite + Vector DB
└── rag_system/                     <-- (Created in Phase 1) Python core/ + web/ codebase
```

---

## 5. Phased Build Plan (No Rush — Step by Step)

- **Planning Phase (Now):** Open `200 Antigravity Files/231/vault/` in Obsidian, inspect the 4 sample notes and templates, and adjust the Properties (`scope`, `client_id`, `category`, `status`) until they feel natural to write and maintain.
- **Phase 1 (Obsidian Core + Local Web UI):** Index `vault/` into local SQLite (`data/`), test Japanese + English hybrid search + reranking + local 16GB LLM answers with clickable `obsidian://` links.
- **Phase 2 (Paperless-ngx Connector):** Connect `core/ingest_paperless.py` to Paperless-ngx's REST API (`/api/documents/`), mapping `Correspondent` -> `client_id` and `Tags` -> allowed RAG documents.
