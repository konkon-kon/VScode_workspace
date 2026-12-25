"""Master repository implementations for swappable COA & Store Alias .txt files."""

from __future__ import annotations

from pathlib import Path

from core.masters.alias_updater import append_alias_to_store_file, validate_new_alias
from core.masters.lookalike_audit import audit_kanji_katakana_lookalikes
from core.masters.models import (
    AccountEntry,
    LookalikeWarning,
    StoreEntry,
    SubAccountEntry,
)
from core.masters.parsers import parse_coa_file, parse_store_alias_file


class MasterFormatNotFinalizedError(NotImplementedError):
    """Legacy exception kept for explicit placeholder guards when parsers are disabled."""


class PlaceholderMasterRepository:
    """Safe placeholder that keeps file paths configurable without reading disk files."""

    def __init__(self, coa_file_path: Path, store_alias_file_path: Path) -> None:
        self.coa_file_path = coa_file_path
        self.store_alias_file_path = store_alias_file_path

    def list_accounts(self) -> list[AccountEntry]:
        raise MasterFormatNotFinalizedError(
            f"Cannot parse COA master file {self.coa_file_path}: "
            "COA_Codes_xxxx.txt format is still work-in-progress. "
            "Finalize the format with the user before implementing the parser."
        )

    def list_subaccounts(self, parent_account_code: str | None = None) -> list[SubAccountEntry]:
        raise MasterFormatNotFinalizedError(
            f"Cannot parse subaccounts from {self.coa_file_path}: "
            "COA_Codes_xxxx.txt format is still work-in-progress."
        )

    def list_stores(self) -> list[StoreEntry]:
        raise MasterFormatNotFinalizedError(
            f"Cannot parse store alias file {self.store_alias_file_path}: "
            "StoreName_Code_Alias_xxxx.txt format is still work-in-progress. "
            "Finalize the format with the user before implementing the parser."
        )

    def list_warnings(self) -> list[LookalikeWarning]:
        return []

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


class FileMasterRepository:
    """File-backed repository reading swappable COA & Store Alias .txt files."""

    def __init__(self, coa_file_path: Path, store_alias_file_path: Path) -> None:
        self.coa_file_path = coa_file_path
        self.store_alias_file_path = store_alias_file_path
        self._accounts: list[AccountEntry] = []
        self._subaccounts: list[SubAccountEntry] = []
        self._stores: list[StoreEntry] = []
        self._warnings: list[LookalikeWarning] = []
        self.reload()

    def reload(self) -> None:
        parsed_accounts, parsed_subaccounts = parse_coa_file(self.coa_file_path)
        parsed_stores = parse_store_alias_file(self.store_alias_file_path)
        warnings = audit_kanji_katakana_lookalikes(
            coa_file=self.coa_file_path,
            accounts=parsed_accounts,
            subaccounts=parsed_subaccounts,
            store_file=self.store_alias_file_path,
            stores=parsed_stores,
        )

        # Swap snapshots only after both files parse cleanly.
        self._accounts = [entry for _, entry in parsed_accounts]
        self._subaccounts = [entry for _, entry in parsed_subaccounts]
        self._stores = [entry for _, entry in parsed_stores]
        self._warnings = warnings

    def list_accounts(self) -> list[AccountEntry]:
        return list(self._accounts)

    def list_subaccounts(self, parent_account_code: str | None = None) -> list[SubAccountEntry]:
        if parent_account_code is None:
            return list(self._subaccounts)
        return [
            entry
            for entry in self._subaccounts
            if entry.parent_account_code == parent_account_code
        ]

    def list_stores(self) -> list[StoreEntry]:
        return list(self._stores)

    def list_warnings(self) -> list[LookalikeWarning]:
        return list(self._warnings)

    def add_store_alias(self, store_id: str, raw_alias: str) -> str:
        target_store = next(
            (store for store in self._stores if store.store_id == store_id),
            None,
        )
        if target_store is None:
            raise KeyError(
                f"Failed to add alias {raw_alias!r}: store_id {store_id!r} was not found "
                f"in {self.store_alias_file_path}."
            )

        existing = [
            target_store.canonical_name,
            target_store.invoice_number,
            target_store.phone_number,
            *target_store.aliases,
        ]
        cleaned = validate_new_alias(raw_alias, existing_aliases=existing)
        append_alias_to_store_file(self.store_alias_file_path, store_id, cleaned)
        self.reload()
        return cleaned


class InMemoryMasterRepository:
    """In-memory fake repository for unit tests and UI prototyping."""

    def __init__(
        self,
        accounts: list[AccountEntry] | None = None,
        stores: list[StoreEntry] | None = None,
        subaccounts: list[SubAccountEntry] | None = None,
        warnings: list[LookalikeWarning] | None = None,
    ) -> None:
        self._accounts: list[AccountEntry] = list(accounts or [])
        self._subaccounts: list[SubAccountEntry] = list(subaccounts or [])
        self._stores: list[StoreEntry] = list(stores or [])
        self._warnings: list[LookalikeWarning] = list(warnings or [])

    def list_accounts(self) -> list[AccountEntry]:
        return list(self._accounts)

    def list_subaccounts(self, parent_account_code: str | None = None) -> list[SubAccountEntry]:
        if parent_account_code is None:
            return list(self._subaccounts)
        return [
            entry
            for entry in self._subaccounts
            if entry.parent_account_code == parent_account_code
        ]

    def list_stores(self) -> list[StoreEntry]:
        return list(self._stores)

    def list_warnings(self) -> list[LookalikeWarning]:
        return list(self._warnings)

    def add_store_alias(self, store_id: str, raw_alias: str) -> str:
        for index, store in enumerate(self._stores):
            if store.store_id != store_id:
                continue
            existing = [
                store.canonical_name,
                store.invoice_number,
                store.phone_number,
                *store.aliases,
            ]
            cleaned = validate_new_alias(raw_alias, existing_aliases=existing)
            updated_store = StoreEntry(
                store_id=store.store_id,
                canonical_name=store.canonical_name,
                aliases=store.aliases + (cleaned,),
                invoice_number=store.invoice_number,
                phone_number=store.phone_number,
                default_patterns=store.default_patterns,
                is_special=store.is_special,
            )
            self._stores[index] = updated_store
            return cleaned

        raise KeyError(
            f"Failed to add alias {raw_alias!r}: store_id {store_id!r} was not found."
        )

    def reload(self) -> None:
        return None
