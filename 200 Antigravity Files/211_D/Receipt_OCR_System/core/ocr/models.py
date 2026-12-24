"""Typed boundary models for receipt OCR and Tab 5 non-receipt document OCR."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date


@dataclass(frozen=True)
class ReceiptOcrResult:
    """Neutral extracted facts from one receipt image (no accounting software rules)."""

    source_filename: str
    sha256: str
    raw_transcript: str
    receipt_date: date | None = None
    store_name_raw: str = ""
    invoice_number: str = ""
    phone_number: str = ""
    total_amount: int = 0
    tax_total: int = 0
    # Keyed by rate_percent (e.g. 10, 8) loaded dynamically from export_profiles/*.json
    taxable_gross_by_rate: dict[int, int] = field(default_factory=dict)
    tax_by_rate: dict[int, int] = field(default_factory=dict)
    non_taxable_amount: int = 0


@dataclass(frozen=True)
class DocumentOcrResult:
    """Output for Tab 5 (non-receipt Document OCR): raw OCR text + cleaned transcript."""

    source_filename: str
    sha256: str
    raw_ocr_text: str
    transcript: str
