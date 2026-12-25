"""Typed boundary models and repository contract for swappable master files."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol

WarningScope = Literal["coa_name", "subaccount_name", "store_key", "store_alias"]


@dataclass(frozen=True)
class AccountEntry:
    """Main account record loaded from COA_Codes_xxxx.txt."""

    code: str
    name: str
    category: str = ""
    short_tag: str = ""


@dataclass(frozen=True)
class SubAccountEntry:
    """Subaccount record under 補助科目 in COA_Codes_xxxx.txt.

    Subaccount codes (e.g., 0011, 0041) can repeat under different parent accounts,
    so the unique identity is always (parent_account_code, code).
    """

    parent_account_code: str
    parent_account_name: str
    code: str
    name: str

    @property
    def key(self) -> tuple[str, str]:
        return (self.parent_account_code, self.code)


@dataclass(frozen=True)
class StoreEntry:
    """Store record loaded from StoreName_Code_Alias_xxxx.txt."""

    store_id: str
    canonical_name: str
    aliases: tuple[str, ...] = field(default_factory=tuple)
    invoice_number: str = ""
    phone_number: str = ""
    default_patterns: tuple[str, ...] = field(default_factory=tuple)
    is_special: bool = False


@dataclass(frozen=True)
class LookalikeWarning:
    """Non-blocking Unicode warning for visually confusable kanji/katakana entries."""

    source_file: Path
    line_number: int
    scope: WarningScope
    text: str
    code: str
    message: str


class MasterRepository(Protocol):
    """Contract isolating the rest of the app from master .txt file parsing details."""

    def list_accounts(self) -> list[AccountEntry]:
        """Return all main accounts from the active COA master file."""
        ...

    def list_subaccounts(self, parent_account_code: str | None = None) -> list[SubAccountEntry]:
        """Return subaccounts from the active COA master file, optionally filtered by parent."""
        ...

    def list_stores(self) -> list[StoreEntry]:
        """Return all stores and aliases from the active store master file."""
        ...

    def list_warnings(self) -> list[LookalikeWarning]:
        """Return Unicode lookalike warnings detected on the last load/reload."""
        ...

    def add_store_alias(self, store_id: str, raw_alias: str) -> str:
        """Validate, persist, and hot-reload a newly learned store alias."""
        ...

    def reload(self) -> None:
        """Reload both master files into memory without restarting the server."""
        ...
