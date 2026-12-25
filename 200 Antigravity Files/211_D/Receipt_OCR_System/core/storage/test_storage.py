"""Colocated tests for core.storage (SQLite repository, safe filenames, EXIF JPG, 2-page PDF)."""

from pathlib import Path

import pymupdf
import pytest
from PIL import Image

from core.storage import (
    ReceiptArchiveMetadata,
    ReceiptRepository,
    ReceiptReviewUpdate,
    ReviewStatus,
    StoredReceipt,
    archive_receipt,
    build_receipt_filename,
    move_original_to_done,
    read_exif_subject,
    sanitize_and_cap_filename,
    sanitize_filename_segment,
    save_exif_archived_jpg,
    save_two_page_receipt_pdf,
)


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


def test_sanitize_filename_segment_strips_illegal_chars_and_reserved_names() -> None:
    assert sanitize_filename_segment('A/B:C*D?E"F<G>H|I\u3000J.') == "ABCDEFGHI J"
    assert sanitize_filename_segment("CON") == "CON_"
    assert sanitize_filename_segment("nul") == "nul_"


def test_build_receipt_filename_stays_short_and_caps_only_store_name(tmp_path: Path) -> None:
    meta = ReceiptArchiveMetadata(
        receipt_date_yyyymmdd="20260918",
        total_amount=9567,
        store_key="Fresco_フレスコ",
        book_label="bis",
    )
    normal = build_receipt_filename(tmp_path, meta, ".jpg")
    assert normal.name == "20260918_RCPT_00009567_Fresco_フレスコbis.jpg"

    long_meta = ReceiptArchiveMetadata(
        receipt_date_yyyymmdd="20260918",
        total_amount=9567,
        store_key="VeryLongStoreName_" + ("あ" * 120),
        book_label="PVT",
    )
    capped = build_receipt_filename(tmp_path, long_meta, ".jpg", max_full_path_length=240)
    assert len(str(capped)) <= 240
    assert capped.name.startswith("20260918_RCPT_00009567_")
    assert capped.name.endswith("PVT.jpg")

    with pytest.raises(ValueError, match="leaves only"):
        sanitize_and_cap_filename(
            target_dir=tmp_path / ("d" * 200),
            prefix="20260918_RCPT_00009567_",
            trimmable_middle="Store",
            suffix="bis",
            extension=".jpg",
            max_full_path_length=220,
        )


def test_exif_jpg_and_two_page_pdf_preserve_selectable_japanese_text(tmp_path: Path) -> None:
    source = tmp_path / "inbox" / "scan.jpg"
    source.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (500, 900), color="white").save(source)

    meta = ReceiptArchiveMetadata(
        receipt_date_yyyymmdd="20261225",
        total_amount=1080,
        store_key="HarmonyYakkyoku_ハーモニー薬局",
        book_label="bis",
        raw_transcript="ハーモニー薬局・能登川店\n合計 ¥1,080",
        journal_summary_lines=("2326 医療費 1080 / 1899 事業主借 1080",),
        invoice_number="T8200001031520",
        tax_total=80,
        sha256="d" * 64,
    )

    jpg_path = tmp_path / "jpg" / "archived.jpg"
    save_exif_archived_jpg(source, jpg_path, meta)
    exif_text = read_exif_subject(jpg_path)
    assert "HarmonyYakkyoku_ハーモニー薬局" in exif_text
    assert "ハーモニー薬局・能登川店" in exif_text
    assert "2326 医療費 1080" in exif_text

    pdf_path = tmp_path / "pdf" / "archived.pdf"
    save_two_page_receipt_pdf(source, pdf_path, meta)

    with pymupdf.open(pdf_path) as doc:
        assert doc.page_count == 2
        assert len(doc[0].get_images()) >= 1
        page2_text = doc[1].get_text()
        assert "HarmonyYakkyoku_ハーモニー薬局" in page2_text
        assert "ハーモニー薬局・能登川店" in page2_text
        assert "2326 医療費 1080" in page2_text
        assert "1,080" in page2_text


def test_archive_receipt_and_move_original_handles_collisions(tmp_path: Path) -> None:
    jpg_dir = tmp_path / "archive_jpg"
    pdf_dir = tmp_path / "archive_pdf"
    done_dir = tmp_path / "_done"
    meta = ReceiptArchiveMetadata(
        receipt_date_yyyymmdd="20261225",
        total_amount=500,
        store_key="Daiso_ダイソー",
        book_label="PVT",
    )

    first_src = tmp_path / "dup.jpg"
    Image.new("RGB", (300, 400), color="white").save(first_src)
    first_archived = archive_receipt(first_src, jpg_dir, pdf_dir, meta, done_dir=done_dir)
    assert first_archived.jpg_path.exists()
    assert first_archived.pdf_path.exists()
    assert first_archived.done_source_path == done_dir / "dup.jpg"
    assert not first_src.exists()

    second_src = tmp_path / "dup.jpg"
    Image.new("RGB", (300, 400), color="white").save(second_src)
    second_archived = archive_receipt(second_src, jpg_dir, pdf_dir, meta, done_dir=done_dir)
    assert second_archived.jpg_path.name.endswith("_02.jpg")
    assert second_archived.pdf_path.name.endswith("_02.pdf")
    assert second_archived.done_source_path == done_dir / "dup_02.jpg"

    third_src = tmp_path / "standalone.jpg"
    Image.new("RGB", (200, 200), color="white").save(third_src)
    moved = move_original_to_done(third_src, done_dir)
    assert moved == done_dir / "standalone.jpg"


def test_sqlite_review_update_archive_and_export_transitions(tmp_path: Path) -> None:
    repo = ReceiptRepository(tmp_path / "receipts.db")
    receipt_id = repo.insert_receipt(
        StoredReceipt(
            receipt_id=None,
            sha256="f" * 64,
            source_filename="r.jpg",
            receipt_date_iso="2026-12-20",
            store_name_raw="Valer",
            matched_store_id="",
            total_amount=500,
            tax_total=45,
            raw_transcript="Valer 500",
        )
    )
    updated = repo.update_receipt_review(
        receipt_id,
        ReceiptReviewUpdate(
            receipt_date_iso="2026-12-21",
            matched_store_id="Valor_バロー",
            total_amount=550,
            tax_total=50,
            book_label="BIS",
            invoice_number="T8200001031520",
            debit_account_code="2325",
            debit_account_name="食料品費",
            credit_account_code="1899",
            credit_account_name="事業主借",
            memo="テスト",
        ),
    )
    assert updated.matched_store_id == "Valor_バロー"
    assert updated.total_amount == 550
    assert updated.debit_account_code == "2325"

    archived = repo.mark_archived(receipt_id, "a.jpg", "a.pdf")
    assert archived.status == ReviewStatus.HUMAN_APPROVED
    assert len(repo.list_receipts(status=ReviewStatus.HUMAN_APPROVED)) == 1

    repo.mark_exported([receipt_id])
    assert len(repo.list_receipts(status=ReviewStatus.EXPORTED)) == 1
