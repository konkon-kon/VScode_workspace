"""Colocated tests for core.export."""

from pathlib import Path

from core.export import (
    JournalExportRow,
    export_rows_to_csv_bytes,
    list_export_profiles,
    load_export_profile,
)

PROFILES_DIR = Path(__file__).resolve().parent.parent.parent / "export_profiles"


def test_wakuwaku_ranran_profile_loads_43_cp932_columns() -> None:
    profile = load_export_profile(PROFILES_DIR / "wakuwaku_ranran.json")

    assert profile.profile_id == "wakuwaku_ranran"
    assert profile.encoding == "cp932"
    assert len(profile.columns) == 43
    assert profile.max_tax_rate_percent == 10
    assert profile.default_daily_tax_mode == "TAX_TOTAL"


def test_all_shipped_export_profiles_validate() -> None:
    profiles = list_export_profiles(PROFILES_DIR)
    profile_ids = {profile.profile_id for profile in profiles}

    assert {"wakuwaku_ranran", "yayoi", "moneyforward"}.issubset(profile_ids)


def test_export_rows_to_csv_bytes_supports_all_three_profiles() -> None:
    row = JournalExportRow(
        receipt_date_iso="2026-12-05",
        debit_code="2325",
        debit_name="食料品費",
        credit_code="1899",
        credit_name="事業主借",
        amount=1100,
        tax_amount=100,
        description="Valor_バロー Valer®",
        memo="メモ",
        invoice_number="T8200001031520",
    )

    wakuwaku = load_export_profile(PROFILES_DIR / "wakuwaku_ranran.json")
    w_csv = export_rows_to_csv_bytes([row], wakuwaku).decode(wakuwaku.encoding)
    assert "2026/12/ 5" in w_csv
    assert "通常取引" in w_csv
    assert "食料品費" in w_csv
    assert "事業主借" in w_csv

    yayoi = load_export_profile(PROFILES_DIR / "yayoi.json")
    y_csv = export_rows_to_csv_bytes([row], yayoi).decode(yayoi.encoding)
    assert "2000" in y_csv
    assert "2026/12/05" in y_csv

    mf = load_export_profile(PROFILES_DIR / "moneyforward.json")
    mf_csv = export_rows_to_csv_bytes([row], mf).decode(mf.encoding)
    assert "T8200001031520" in mf_csv
    assert "Valer®" in mf_csv
