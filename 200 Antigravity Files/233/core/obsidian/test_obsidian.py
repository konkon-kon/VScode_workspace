"""Colocated unit tests for core.obsidian read-only task extraction."""

from pathlib import Path

from core.obsidian import detect_project_id, extract_project_tasks, resolve_obsidian_vault_path


def test_detect_project_id_prefers_proj_tag_then_title() -> None:
    assert detect_project_id("Receipt OCR", ["233-sync", "proj:211_D"]) == "211_D"
    assert detect_project_id("Project 231 — Local RAG", []) == "231"
    assert detect_project_id("Building Rental Contract", ["cat:contract"]) is None


def test_extract_project_tasks_prioritizes_bugs_active_tasks_and_skips_templates(tmp_path: Path) -> None:
    (tmp_path / "211_D   Active_Tasks.md").write_text(
        "\n".join(
            [
                "# Active Tasks",
                "> [!todo]+ [ ] 2026-12-17 | Finalize COA_Codes format (Human)",
                "> [!done]- [x] 2026-12-17 | Already finished task (AI)",
                "> [!bug]+ [ ] 2026-12-18 | Fix Japanese date parser crash (AI)",
            ]
        ),
        encoding="utf-8",
    )
    (tmp_path / "211_D   Design and Feature Requests.md").write_text(
        "\n".join(
            [
                "> [!todo]+ [ ] YYYY-MM-DD | (Write your next request title here) (Human)",
                "> [!todo]+ [ ] 2026-12-19 | Connect to GitHub",
                "- [ ] Optional dark mode polish",
            ]
        ),
        encoding="utf-8",
    )
    # Conflict file must be ignored completely
    (tmp_path / "211_D   Active_Tasks_Conflict.md").write_text(
        "> [!bug]+ [ ] Should not be read",
        encoding="utf-8",
    )

    tasks = extract_project_tasks(tmp_path, "211_D")
    assert [t.title for t in tasks] == [
        "Fix Japanese date parser crash",
        "Finalize COA_Codes format",
        "Connect to GitHub",
        "Optional dark mode polish",
    ]
    assert [t.priority for t in tasks] == ["P0", "P1", "P2", "P3"]
    assert tasks[0].owner == "AI"
    assert tasks[1].owner == "Human"
    assert tasks[1].created_date == "2026-12-17"


def test_resolve_obsidian_vault_path_supports_custom_and_auto(tmp_path: Path) -> None:
    custom_vault = tmp_path / "MyVault"
    custom_vault.mkdir()
    resolved, source = resolve_obsidian_vault_path(str(custom_vault), tmp_path)
    assert resolved == custom_vault
    assert source == "custom"

    missing = tmp_path / "DoesNotExist"
    resolved_missing, source_missing = resolve_obsidian_vault_path(str(missing), tmp_path)
    assert resolved_missing == missing
    assert source_missing == "custom-missing"
