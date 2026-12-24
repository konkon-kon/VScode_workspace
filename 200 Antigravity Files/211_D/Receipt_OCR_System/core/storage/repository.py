"""SQLite repository storing neutral receipt facts and SHA-256 duplicate index."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from core.storage.models import ReviewStatus, StoredReceipt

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
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
"""


class ReceiptRepository:
    """Thin SQLite store for neutral receipt history (never stores COA or store masters)."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = db_path
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        with self._connect() as conn:
            conn.executescript(_SCHEMA_SQL)

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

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
                    matched_store_id, total_amount, tax_total, raw_transcript, status
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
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
                ),
            )
            return int(cursor.lastrowid or 0)

    def list_receipts(self) -> list[StoredReceipt]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM receipts ORDER BY receipt_id ASC").fetchall()

        return [
            StoredReceipt(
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
            )
            for row in rows
        ]
