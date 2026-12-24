"""Colocated tests for core.masters."""

from pathlib import Path

import pytest

from core.masters import (
    AccountEntry,
    AliasValidationError,
    InMemoryMasterRepository,
    MasterFormatNotFinalizedError,
    PlaceholderMasterRepository,
    StoreEntry,
    validate_new_alias,
)


def test_placeholder_repository_refuses_to_parse_wip_files() -> None:
    repo = PlaceholderMasterRepository(
        coa_file_path=Path("COA_Codes_FULL.txt"),
        store_alias_file_path=Path("StoreName_Code_Alias.txt"),
    )

    with pytest.raises(MasterFormatNotFinalizedError, match="COA_Codes_xxxx.txt"):
        repo.list_accounts()

    with pytest.raises(MasterFormatNotFinalizedError, match="StoreName_Code_Alias_xxxx.txt"):
        repo.list_stores()


def test_validate_new_alias_blocks_short_or_duplicate_entries() -> None:
    with pytest.raises(AliasValidationError, match="at least 2 characters"):
        validate_new_alias("V", existing_aliases=[])

    with pytest.raises(AliasValidationError, match="already exists"):
        validate_new_alias("  valor ", existing_aliases=["Valor"])

    assert validate_new_alias("  Valer®  ", existing_aliases=["Valor"]) == "Valer®"


def test_in_memory_repository_appends_and_hot_reloads_alias() -> None:
    repo = InMemoryMasterRepository(
        accounts=[AccountEntry(code="2470", name="消耗品費")],
        stores=[StoreEntry(store_id="ST001", canonical_name="バロー", aliases=("Valor",))],
    )

    added = repo.add_store_alias("ST001", "  Valer® ")

    assert added == "Valer®"
    assert repo.list_stores()[0].aliases == ("Valor", "Valer®")
