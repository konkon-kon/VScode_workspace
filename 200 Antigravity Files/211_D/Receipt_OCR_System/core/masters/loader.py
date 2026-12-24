"""Placeholder loader for WIP COA_Codes_xxxx.txt and StoreName_Code_Alias_xxxx.txt.

IMPORTANT: Per GEMINI.md and Obsidian Notes/Active_Tasks.md, the formats of both
.txt files are still being designed by the user. Do NOT hardcode parsers here
until the user confirms the finalized formats.
"""

from __future__ import annotations

from pathlib import Path

from core.masters.alias_updater import validate_new_alias
from core.masters.models import AccountEntry, StoreEntry


class MasterFormatNotFinalizedError(NotImplementedError):
    """Raised when attempting to parse a WIP master .txt file before its format is finalized."""


class PlaceholderMasterRepository:
    """Safe placeholder that keeps file paths configurable without hardcoding parsers."""

    def __init__(self, coa_file_path: Path, store_alias_file_path: Path) -> None:
        self.coa_file_path = coa_file_path
        self.store_alias_file_path = store_alias_file_path

    def list_accounts(self) -> list[AccountEntry]:
        raise MasterFormatNotFinalizedError(
            f"Cannot parse COA master file {self.coa_file_path}: "
            "COA_Codes_xxxx.txt format is still work-in-progress. "
            "Finalize the format with the user before implementing the parser."
        )

    def list_stores(self) -> list[StoreEntry]:
        raise MasterFormatNotFinalizedError(
            f"Cannot parse store alias file {self.store_alias_file_path}: "
            "StoreName_Code_Alias_xxxx.txt format is still work-in-progress. "
            "Finalize the format with the user before implementing the parser."
        )

    def add_store_alias(self, store_id: str, raw_alias: str) -> str:
        raise MasterFormatNotFinalizedError(
            f"Cannot append alias {raw_alias!r} for store {store_id!r} to "
            f"{self.store_alias_file_path}: StoreName_Code_Alias_xxxx.txt format "
            "is still work-in-progress."
        )

    def reload(self) -> None:
        raise MasterFormatNotFinalizedError(
            f"Cannot reload WIP master files ({self.coa_file_path}, "
            f"{self.store_alias_file_path}) until their formats are finalized."
        )


class InMemoryMasterRepository:
    """In-memory fake repository for unit tests and UI prototyping while .txt formats are WIP."""

    def __init__(
        self,
        accounts: list[AccountEntry] | None = None,
        stores: list[StoreEntry] | None = None,
    ) -> None:
        self._accounts: list[AccountEntry] = list(accounts or [])
        self._stores: list[StoreEntry] = list(stores or [])

    def list_accounts(self) -> list[AccountEntry]:
        return list(self._accounts)

    def list_stores(self) -> list[StoreEntry]:
        return list(self._stores)

    def add_store_alias(self, store_id: str, raw_alias: str) -> str:
        for index, store in enumerate(self._stores):
            if store.store_id != store_id:
                continue
            existing = list(store.aliases) + [store.canonical_name]
            cleaned = validate_new_alias(raw_alias, existing_aliases=existing)
            updated_store = StoreEntry(
                store_id=store.store_id,
                canonical_name=store.canonical_name,
                aliases=store.aliases + (cleaned,),
                invoice_number=store.invoice_number,
                phone_number=store.phone_number,
            )
            self._stores[index] = updated_store
            return cleaned

        raise KeyError(
            f"Failed to add alias {raw_alias!r}: store_id {store_id!r} was not found."
        )

    def reload(self) -> None:
        return None
