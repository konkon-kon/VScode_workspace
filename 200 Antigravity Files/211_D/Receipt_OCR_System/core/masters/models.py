"""Typed boundary models and repository contract for swappable master files."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Protocol


@dataclass(frozen=True)
class AccountEntry:
    """Minimal account record loaded from COA_Codes_xxxx.txt once its format is finalized."""

    code: str
    name: str
    category: str = ""


@dataclass(frozen=True)
class StoreEntry:
    """Minimal store record loaded from StoreName_Code_Alias_xxxx.txt once finalized."""

    store_id: str
    canonical_name: str
    aliases: tuple[str, ...] = field(default_factory=tuple)
    invoice_number: str = ""
    phone_number: str = ""


class MasterRepository(Protocol):
    """Contract isolating the rest of the app from WIP .txt file formats."""

    def list_accounts(self) -> list[AccountEntry]:
        """Return all accounts from the active COA master file."""
        ...

    def list_stores(self) -> list[StoreEntry]:
        """Return all stores and aliases from the active store master file."""
        ...

    def add_store_alias(self, store_id: str, raw_alias: str) -> str:
        """Validate, persist, and hot-reload a newly learned store alias."""
        ...

    def reload(self) -> None:
        """Reload both master files into memory without restarting the server."""
        ...
