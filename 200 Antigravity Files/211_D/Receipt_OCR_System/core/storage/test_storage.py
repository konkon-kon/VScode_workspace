"""Colocated tests for core.storage."""

from pathlib import Path

import pytest

from core.storage import ReceiptRepository, ReviewStatus, StoredReceipt


def test_sqlite_repository_saves_neutral_receipt_and_blocks_duplicate_sha256(
    tmp_path: Path,
) -> None:
    repo = ReceiptRepository(tmp_path / "receipts.db")
    receipt = StoredReceipt(
        receipt_id=None,
        sha256="a" * 64,
        source_filename="receipt_001.jpg",
        receipt_date_iso="2026-12-17",
        store_name_raw="Valer®",
        matched_store_id="ST001",
        total_amount=1100,
        tax_total=100,
        raw_transcript="Valer® 合計 1,100",
        status=ReviewStatus.PENDING_REVIEW,
    )

    inserted_id = repo.insert_receipt(receipt)
    assert inserted_id > 0
    assert repo.exists_by_sha256("a" * 64) is True
    assert len(repo.list_receipts()) == 1

    with pytest.raises(ValueError, match="Duplicate receipt blocked"):
        repo.insert_receipt(receipt)
