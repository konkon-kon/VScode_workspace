"""Colocated tests for core.export."""

from pathlib import Path

from core.export import list_export_profiles, load_export_profile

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
