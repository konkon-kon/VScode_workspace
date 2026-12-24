"""Public boundary for the read-only Obsidian task extractor feature."""

from core.obsidian.task_extractor import (
    ObsidianTask,
    detect_project_id,
    extract_project_tasks,
    resolve_obsidian_vault_path,
)

__all__ = [
    "ObsidianTask",
    "detect_project_id",
    "extract_project_tasks",
    "resolve_obsidian_vault_path",
]
