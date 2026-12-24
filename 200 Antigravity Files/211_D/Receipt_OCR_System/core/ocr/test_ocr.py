"""Colocated tests for core.ocr."""

from pathlib import Path

from PIL import Image

from core.ocr import (
    calculate_max_plausible_tax,
    compute_sha256,
    deduplicate_and_guard_tax,
    prepare_image_for_vlm,
)


def test_tax_guard_matches_documented_formula_for_10_percent_profile() -> None:
    assert calculate_max_plausible_tax(total_amount=1100, max_tax_rate_percent=10) == 101
    assert calculate_max_plausible_tax(total_amount=0, max_tax_rate_percent=10) == 0


def test_deduplicate_and_guard_tax_prevents_double_counting() -> None:
    # Duplicate tax lines on the same receipt (e.g., Fresco summary repeat)
    assert deduplicate_and_guard_tax([80, 80], total_amount=1080, max_tax_rate_percent=10) == 80
    # Separate 8% + 10% tax amounts that stay within plausible bound
    assert deduplicate_and_guard_tax([40, 50], total_amount=1100, max_tax_rate_percent=10) == 90
    # Total tax + component both captured -> falls back to largest plausible value
    assert deduplicate_and_guard_tax([90, 40, 50], total_amount=1100, max_tax_rate_percent=10) == 90


def test_prepare_image_resizes_long_edge_and_hashes_file(tmp_path: Path) -> None:
    image_path = tmp_path / "tall_receipt.jpg"
    Image.new("RGB", (1000, 3000), color="white").save(image_path)

    digest = compute_sha256(image_path)
    resized = prepare_image_for_vlm(image_path, max_long_edge=1500)

    assert len(digest) == 64
    assert resized.size == (500, 1500)
