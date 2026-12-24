"""Typed boundary models for neutral receipt records persisted in SQLite."""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum


class ReviewStatus(StrEnum):
    """Lifecycle status of a receipt in the review workflow."""

    PENDING_REVIEW = "pending_review"
    HUMAN_APPROVED = "human_approved"
    EXPORTED = "exported"


@dataclass(frozen=True)
class StoredReceipt:
    """Neutral receipt fact row stored in SQLite (independent of accounting app rules)."""

    receipt_id: int | None
    sha256: str
    source_filename: str
    receipt_date_iso: str
    store_name_raw: str
    matched_store_id: str
    total_amount: int
    tax_total: int
    raw_transcript: str
    status: ReviewStatus = ReviewStatus.PENDING_REVIEW
