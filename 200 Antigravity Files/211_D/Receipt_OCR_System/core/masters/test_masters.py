"""Colocated tests for core.masters."""

from pathlib import Path

import pytest

from core.masters import (
    AccountEntry,
    AliasValidationError,
    FileMasterRepository,
    InMemoryMasterRepository,
    MasterFormatNotFinalizedError,
    MasterParseError,
    PlaceholderMasterRepository,
    StoreEntry,
    SubAccountEntry,
    audit_kanji_katakana_lookalikes,
    parse_coa_file,
    parse_store_alias_file,
    validate_new_alias,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
MASTERS_DIR = PROJECT_ROOT.parent


def test_placeholder_repository_refuses_to_parse_wip_files() -> None:
    repo = PlaceholderMasterRepository(
        coa_file_path=Path("COA_Codes_FULL.txt"),
        store_alias_file_path=Path("StoreName_Code_Alias.txt"),
    )

    with pytest.raises(MasterFormatNotFinalizedError, match="COA_Codes_xxxx.txt"):
        repo.list_accounts()

    with pytest.raises(MasterFormatNotFinalizedError, match="StoreName_Code_Alias_xxxx.txt"):
        repo.list_stores()


def test_validate_new_alias_blocks_short_duplicate_or_delimiter_entries() -> None:
    with pytest.raises(AliasValidationError, match="at least 2 characters"):
        validate_new_alias("V", existing_aliases=[])

    with pytest.raises(AliasValidationError, match="already exists"):
        validate_new_alias("  valor ", existing_aliases=["Valor"])

    with pytest.raises(AliasValidationError, match="reserved as a delimiter"):
        validate_new_alias("Val|er", existing_aliases=[])

    with pytest.raises(AliasValidationError, match="newline"):
        validate_new_alias("Val\ner", existing_aliases=[])

    assert validate_new_alias("  Valer\u3000®  ", existing_aliases=["Valor"]) == "Valer ®"


def test_in_memory_repository_appends_and_hot_reloads_alias() -> None:
    repo = InMemoryMasterRepository(
        accounts=[AccountEntry(code="2470", name="消耗品費")],
        stores=[StoreEntry(store_id="ST001", canonical_name="バロー", aliases=("Valor",))],
    )

    added = repo.add_store_alias("ST001", "  Valer® ")

    assert added == "Valer®"
    assert repo.list_stores()[0].aliases == ("Valor", "Valer®")


def test_parse_coa_concise_skips_ignore_block_and_supports_optional_tag(tmp_path: Path) -> None:
    coa = tmp_path / "COA_Codes_CONCISE.txt"
    coa.write_text(
        "\n".join(
            [
                ">>>>> Ignore Start <<<<<",
                "9999\tignored",
                ">>>>> Ignore End <<<<<",
                "コード\t名称",
                "1899\t事業主借",
                "2325\t食料品費 | a-syoku",
            ]
        ),
        encoding="utf-8",
    )

    accounts, subaccounts = parse_coa_file(coa)

    assert len(accounts) == 2
    assert subaccounts == []
    assert accounts[0][1] == AccountEntry(code="1899", name="事業主借")
    assert accounts[1][1] == AccountEntry(code="2325", name="食料品費", short_tag="a-syoku")


def test_parse_coa_full_parses_categories_and_repeated_subaccount_codes(tmp_path: Path) -> None:
    coa = tmp_path / "COA_Codes_FULL.txt"
    coa.write_text(
        "\n".join(
            [
                "勘定科目",
                "コード\t名称",
                "\t  流動資産",
                "1020\t普通預金",
                "1530\t未払金",
                "----------------------------------",
                "補助科目",
                "コード\t名称",
                "1020\t普通預金   ------------",
                "0011\tBISゆうちょ銀",
                "0041\t滋賀銀行",
                "1530\t未払金   ------------",
                "0011\tBIS郵貯Mst",
                "0041\tPVT滋銀Vis",
            ]
        ),
        encoding="utf-8",
    )

    accounts, subaccounts = parse_coa_file(coa)

    assert [entry.code for _, entry in accounts] == ["1020", "1530"]
    assert all(entry.category == "流動資産" for _, entry in accounts)
    assert len(subaccounts) == 4
    keys = [entry.key for _, entry in subaccounts]
    assert keys == [("1020", "0011"), ("1020", "0041"), ("1530", "0011"), ("1530", "0041")]


def test_parse_coa_errors_on_unclosed_ignore_missing_tab_and_duplicate_code(tmp_path: Path) -> None:
    unclosed = tmp_path / "unclosed.txt"
    unclosed.write_text(">>>>> Ignore Start <<<<<\n1000\t現金\n", encoding="utf-8")
    with pytest.raises(MasterParseError, match="unclosed"):
        parse_coa_file(unclosed)

    missing_tab = tmp_path / "missing_tab.txt"
    missing_tab.write_text("1000 現金\n", encoding="utf-8")
    with pytest.raises(MasterParseError, match="expected Code<TAB>Name"):
        parse_coa_file(missing_tab)

    dup = tmp_path / "dup.txt"
    dup.write_text("1000\t現金\n1000\t小口現金\n", encoding="utf-8")
    with pytest.raises(MasterParseError, match="duplicate account code"):
        parse_coa_file(dup)


def test_parse_store_alias_classifies_identifiers_and_cleans_whitespace(tmp_path: Path) -> None:
    store_file = tmp_path / "StoreName_Code_Alias.txt"
    store_file.write_text(
        "\n".join(
            [
                ">>>>> Ignore Start <<<<<",
                "ALPlaza_アルプラザ : | old_duplicate",
                ">>>>> Ignore End <<<<<",
                "# Comment line",
                (
                    "ALPlaza_アルプラザ\t: P_FOOD, P_DAILY "
                    "|T3160001008726\t| alpla\u3000 | Al Plaza\u3000| "
                ),
                "HarmonyYakkyoku_ハーモニー薬局\t: 2326 | 0748-36-2630 | 八一モ二一薬局 |",
                "ZzOther_その他\t:",
            ]
        ),
        encoding="utf-8",
    )

    stores = parse_store_alias_file(store_file)

    assert len(stores) == 3
    al_plaza = stores[0][1]
    assert al_plaza.default_patterns == ("P_FOOD", "P_DAILY")
    assert al_plaza.invoice_number == "T3160001008726"
    assert al_plaza.aliases == ("alpla", "Al Plaza")
    assert al_plaza.is_special is False

    harmony = stores[1][1]
    assert harmony.default_patterns == ("2326",)
    assert harmony.phone_number == "0748-36-2630"
    assert harmony.aliases == ("八一モ二一薬局",)

    other = stores[2][1]
    assert other.is_special is True
    assert other.canonical_name == "その他"


def test_parse_store_alias_errors_on_duplicate_or_missing_colon(tmp_path: Path) -> None:
    dup = tmp_path / "dup.txt"
    dup.write_text("Valor_バロー :\nValor_バロー : | valo\n", encoding="utf-8")
    with pytest.raises(MasterParseError, match="duplicate store key"):
        parse_store_alias_file(dup)

    no_colon = tmp_path / "no_colon.txt"
    no_colon.write_text("Valor_バロー | valo\n", encoding="utf-8")
    with pytest.raises(MasterParseError, match="expected 'StoreKey : ...'"):
        parse_store_alias_file(no_colon)


def test_lookalike_audit_warns_on_dirty_keys_halfwidth_and_missing_twins() -> None:
    warnings = audit_kanji_katakana_lookalikes(
        coa_file=Path("COA.txt"),
        accounts=[(5, AccountEntry(code="2470", name="消耗品費"))],
        subaccounts=[(12, SubAccountEntry("1020", "普通預金", "0011", "ﾕｳﾁｮ"))],
        store_file=Path("Store.txt"),
        stores=[
            (
                10,
                StoreEntry(
                    store_id="HarmonyYakkyoku_八一モ二一薬局",
                    canonical_name="八一モ二一薬局",
                    aliases=("八一モ二一薬局",),
                ),
            ),
            (
                11,
                StoreEntry(
                    store_id="Shop_ショップ",
                    canonical_name="ショップ",
                    aliases=("力タログ販売",),
                ),
            ),
        ],
    )

    codes = {(w.scope, w.code) for w in warnings}
    assert ("subaccount_name", "halfwidth_katakana") in codes
    assert ("store_key", "lookalike_kanji") in codes
    assert ("store_alias", "missing_katakana_twin") in codes

    harmony_warning = next(w for w in warnings if w.scope == "store_key")
    assert "HarmonyYakkyoku_ハーモニー薬局" in harmony_warning.message


def test_lookalike_audit_passes_clean_key_with_covered_ocr_aliases() -> None:
    warnings = audit_kanji_katakana_lookalikes(
        coa_file=Path("COA.txt"),
        accounts=[(1, AccountEntry(code="2325", name="食料品費"))],
        subaccounts=[],
        store_file=Path("Store.txt"),
        stores=[
            (
                59,
                StoreEntry(
                    store_id="HarmonyYakkyoku_ハーモニー薬局",
                    canonical_name="ハーモニー薬局",
                    aliases=("八一モ二一薬局", "八一モ二一薬局・能登川店"),
                ),
            ),
            (
                70,
                StoreEntry(
                    store_id="Nichii_ニチイ",
                    canonical_name="ニチイ",
                    aliases=("二チイ学館", "ニチイ学館"),
                ),
            ),
        ],
    )

    assert warnings == []


def test_file_master_repository_swaps_files_appends_alias_and_reloads(tmp_path: Path) -> None:
    coa_full = tmp_path / "COA_FULL.txt"
    coa_concise = tmp_path / "COA_CONCISE.txt"
    store_file = tmp_path / "Store_A.txt"

    coa_full.write_text(
        "1020\t普通預金\n補助科目\n1020\t普通預金 ---\n0011\tBISゆうちょ銀\n",
        encoding="utf-8",
    )
    coa_concise.write_text("2325\t食料品費\n", encoding="utf-8")
    store_file.write_bytes(
        b">>>>> Ignore Start <<<<<\r\n"
        b"Valor_\xe3\x83\x90\xe3\x83\xad\xe3\x83\xbc : | ignored\r\n"
        b">>>>> Ignore End <<<<<\r\n"
        b"Valor_\xe3\x83\x90\xe3\x83\xad\xe3\x83\xbc : | valo |\r\n"
    )

    repo = FileMasterRepository(coa_file_path=coa_full, store_alias_file_path=store_file)
    assert len(repo.list_accounts()) == 1
    assert len(repo.list_subaccounts(parent_account_code="1020")) == 1
    assert repo.list_warnings() == []

    added = repo.add_store_alias("Valor_バロー", "  Valer® ")
    assert added == "Valer®"
    assert repo.list_stores()[0].aliases == ("valo", "Valer®")

    raw_after = store_file.read_text(encoding="utf-8")
    assert ">>>>> Ignore Start <<<<<" in raw_after
    assert "Valor_バロー : | valo | Valer®\r\n" in store_file.read_bytes().decode("utf-8")

    with pytest.raises(AliasValidationError, match="reserved as a delimiter"):
        repo.add_store_alias("Valor_バロー", "bad|alias")

    swapped = FileMasterRepository(coa_file_path=coa_concise, store_alias_file_path=store_file)
    assert [a.code for a in swapped.list_accounts()] == ["2325"]
    assert swapped.list_subaccounts() == []


def test_real_master_files_parse_cleanly_with_zero_warnings() -> None:
    coa_full = MASTERS_DIR / "COA_Codes_FULL.txt"
    coa_concise = MASTERS_DIR / "COA_Codes_CONCISE.txt"
    store_file = MASTERS_DIR / "StoreName_Code_Alias.txt"
    if not (coa_full.is_file() and coa_concise.is_file() and store_file.is_file()):
        pytest.skip("Real master .txt files are not present in this checkout.")

    full_repo = FileMasterRepository(coa_file_path=coa_full, store_alias_file_path=store_file)
    assert len(full_repo.list_accounts()) == 130
    assert len(full_repo.list_subaccounts()) == 10
    assert len(full_repo.list_subaccounts(parent_account_code="1020")) == 6
    assert len(full_repo.list_subaccounts(parent_account_code="1530")) == 2
    assert len(full_repo.list_subaccounts(parent_account_code="2000")) == 2
    assert len(full_repo.list_stores()) == 45
    assert full_repo.list_warnings() == []

    stores_by_id = {store.store_id: store for store in full_repo.list_stores()}
    assert stores_by_id["HarmonyYakkyoku_ハーモニー薬局"].phone_number == "0748-36-2630"
    assert stores_by_id["ALPlaza_アルプラザ"].invoice_number == "T3160001008726"
    assert stores_by_id["ZzOther_その他"].is_special is True

    concise_repo = FileMasterRepository(coa_file_path=coa_concise, store_alias_file_path=store_file)
    assert len(concise_repo.list_accounts()) == 8
    assert concise_repo.list_subaccounts() == []
    assert concise_repo.list_warnings() == []
