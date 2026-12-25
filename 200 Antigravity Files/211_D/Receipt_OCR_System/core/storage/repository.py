"""SQLite repository storing neutral receipt facts and SHA-256 duplicate index."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from core.storage.models import ReceiptReviewUpdate, ReviewStatus, StoredReceipt

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS receipts (
    receipt_id INTEGER PRIMARY KEY AUTOINCREMENT,
    sha256 TEXT NOT NULL UNIQUE,
    source_filename TEXT NOT NULL,
    receipt_date_iso TEXT NOT NULL,
    store_name_raw TEXT NOT NULL,
    matched_store_id TEXT NOT NULL,
    total_amount INTEGER NOT NULL,
    tax_total INTEGER NOT NULL,
    raw_transcript TEXT NOT NULL,
    status TEXT NOT NULL,
    book_label TEXT NOT NULL DEFAULT '',
    invoice_number TEXT NOT NULL DEFAULT '',
    debit_account_code TEXT NOT NULL DEFAULT '',
    debit_account_name TEXT NOT NULL DEFAULT '',
    credit_account_code TEXT NOT NULL DEFAULT '',
    credit_account_name TEXT NOT NULL DEFAULT '',
    memo TEXT NOT NULL DEFAULT '',
    archived_jpg_path TEXT NOT NULL DEFAULT '',
    archived_pdf_path TEXT NOT NULL DEFAULT '',
    source_image_path TEXT NOT NULL DEFAULT '',
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""

_MIGRATION_COLUMNS = (
    "book_label",
    "invoice_number",
    "debit_account_code",
    "debit_account_name",
    "credit_account_code",
    "credit_account_name",
    "memo",
    "archived_jpg_path",
    "archived_pdf_path",
    "source_image_path",
)


def _row_to_receipt(row: sqlite3.Row) -> StoredReceipt:
    return StoredReceipt(
        receipt_id=int(row["receipt_id"]),
        sha256=str(row["sha256"]),
        source_filename=str(row["source_filename"]),
        receipt_date_iso=str(row["receipt_date_iso"]),
        store_name_raw=str(row["store_name_raw"]),
        matched_store_id=str(row["matched_store_id"]),
        total_amount=int(row["total_amount"]),
        tax_total=int(row["tax_total"]),
        raw_transcript=str(row["raw_transcript"]),
        status=ReviewStatus(str(row["status"])),
        book_label=str(row["book_label"]),
        invoice_number=str(row["invoice_number"]),
        debit_account_code=str(row["debit_account_code"]),
        debit_account_name=str(row["debit_account_name"]),
        credit_account_code=str(row["credit_account_code"]),
        credit_account_name=str(row["credit_account_name"]),
        memo=str(row["memo"]),
        archived_jpg_path=str(row["archived_jpg_path"]),
        archived_pdf_path=str(row["archived_pdf_path"]),
        source_image_path=str(row["source_image_path"]),
    )


class ReceiptRepository:
    """Thin SQLite store for neutral receipt history (never stores COA or store masters)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)
            self._ensure_columns(conn)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _ensure_columns(self, conn: sqlite3.Connection) -> None:
        existing = {
            str(row["name"]) for row in conn.execute("PRAGMA table_info(receipts)").fetchall()
        }
        for column_name in _MIGRATION_COLUMNS:
            if column_name in existing:
                continue
            conn.execute(
                f"ALTER TABLE receipts ADD COLUMN {column_name} TEXT NOT NULL DEFAULT ''"
            )

    def exists_by_sha256(self, sha256: str) -> bool:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM receipts WHERE sha256 = ? LIMIT 1",
                (sha256,),
            ).fetchone()
        return row is not None

    def insert_receipt(self, receipt: StoredReceipt) -> int:
        if self.exists_by_sha256(receipt.sha256):
            raise ValueError(
                f"Duplicate receipt blocked for {receipt.source_filename!r}: "
                f"SHA-256 {receipt.sha256} already exists in {self.db_path}."
            )

        with self._connect() as conn:
            cursor = conn.execute(
                """
                INSERT INTO receipts (
                    sha256, source_filename, receipt_date_iso, store_name_raw,
                    matched_store_id, total_amount, tax_total, raw_transcript, status,
                    book_label, invoice_number, debit_account_code, debit_account_name,
                    credit_account_code, credit_account_name, memo,
                    archived_jpg_path, archived_pdf_path, source_image_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.sha256,
                    receipt.source_filename,
                    receipt.receipt_date_iso,
                    receipt.store_name_raw,
                    receipt.matched_store_id,
                    receipt.total_amount,
                    receipt.tax_total,
                    receipt.raw_transcript,
                    receipt.status.value,
                    receipt.book_label,
                    receipt.invoice_number,
                    receipt.debit_account_code,
                    receipt.debit_account_name,
                    receipt.credit_account_code,
                    receipt.credit_account_name,
                    receipt.memo,
                    receipt.archived_jpg_path,
                    receipt.archived_pdf_path,
                    receipt.source_image_path,
                ),
            )
            return int(cursor.lastrowid or 0)

    def get_receipt(self, receipt_id: int) -> StoredReceipt | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM receipts WHERE receipt_id = ? LIMIT 1",
                (receipt_id,),
            ).fetchone()
        if row is None:
            return None
        return _row_to_receipt(row)

    def list_receipts(self, status: ReviewStatus | None = None) -> list[StoredReceipt]:
        with self._connect() as conn:
            if status is None:
                rows = conn.execute("SELECT * FROM receipts ORDER BY receipt_id ASC").fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM receipts WHERE status = ? ORDER BY receipt_id ASC",
                    (status.value,),
                ).fetchall()
        return [_row_to_receipt(row) for row in rows]

    def update_receipt_review(
        self,
        receipt_id: int,
        update: ReceiptReviewUpdate,
        status: ReviewStatus | None = None,
    ) -> StoredReceipt:
        existing = self.get_receipt(receipt_id)
        if existing is None:
            raise KeyError(f"Receipt #{receipt_id} was not found in {self.db_path}.")

        next_status = status.value if status is not None else existing.status.value
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE receipts SET
                    receipt_date_iso = ?,
                    matched_store_id = ?,
                    total_amount = ?,
                    tax_total = ?,
                    book_label = ?,
                    invoice_number = ?,
                    debit_account_code = ?,
                    debit_account_name = ?,
                    credit_account_code = ?,
                    credit_account_name = ?,
                    memo = ?,
                    status = ?
                WHERE receipt_id = ?
                """,
                (
                    update.receipt_date_iso,
                    update.matched_store_id,
                    int(update.total_amount),
                    int(update.tax_total),
                    update.book_label,
                    update.invoice_number,
                    update.debit_account_code,
                    update.debit_account_name,
                    update.credit_account_code,
                    update.credit_account_name,
                    update.memo,
                    next_status,
                    receipt_id,
                ),
            )
        updated = self.get_receipt(receipt_id)
        assert updated is not None
        return updated

    def mark_archived(
        self,
        receipt_id: int,
        archived_jpg_path: str,
        archived_pdf_path: str,
        status: ReviewStatus = ReviewStatus.HUMAN_APPROVED,
    ) -> StoredReceipt:
        if self.get_receipt(receipt_id) is None:
            raise KeyError(f"Receipt #{receipt_id} was not found in {self.db_path}.")
        with self._connect() as conn:
            conn.execute(
                """
                UPDATE receipts SET
                    archived_jpg_path = ?,
                    archived_pdf_path = ?,
                    status = ?
                WHERE receipt_id = ?
                """,
                (archived_jpg_path, archived_pdf_path, status.value, receipt_id),
            )
        updated = self.get_receipt(receipt_id)
        assert updated is not None
        return updated

    def mark_exported(self, receipt_ids: list[int]) -> None:
        if not receipt_ids:
            return
        placeholders = ",".join("?" for _ in receipt_ids)
        with self._connect() as conn:
            conn.execute(
                f"UPDATE receipts SET status = ? WHERE receipt_id IN ({placeholders})",
                [ReviewStatus.EXPORTED.value, *receipt_ids],
            )
