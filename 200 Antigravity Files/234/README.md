# Project `234` — Agricultural Land Use & Crop Planner

Local browser app for **crop rotation planning**, **field work logging** (rotary cultivation, seed planting, fertilizing, weeding, harvesting), and **comparing actual work against standard/recommended crop timelines** to improve next-year planning.

## Obsidian Docs (Source of Truth)
- Start Here & Roadmap: `Obsidian Notes AI Agent project/234   00___LAND & CROP PLANNER.md`
- Design & Feature Requests: `Obsidian Notes AI Agent project/234   Design and Feature Requests.md`

## Planned Folder Structure (Feature-First, Human-First)
```text
200 Antigravity Files/234/
├── README.md
├── docs/              # Architecture spec, crop templates & UI mockups (Phase 1)
├── core/              # Shared Python business logic (plots, rotation rules, work logs, plan-vs-actual)
├── web/               # Local browser app (Plot Rotation Matrix, Season Gantt, Field Work Log)
└── data/              # Dummy dev SQLite DB (excluded from Git; wire --data-dir / APP_DATA_DIR from Day 1 for real live data outside VScode_workapace)
```
