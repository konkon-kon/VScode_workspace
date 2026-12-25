"""Store identification: invoice number (T + 13 digits) -> phone -> store name/alias."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

from core.masters import StoreEntry
from core.matching.models import StoreMatch

_INVOICE_PATTERN = re.compile(r"T\d{13}")
_PHONE_PATTERN = re.compile(r"0\d{1,4}[-\s(]*\d{1,4}[-\s)]*\d{3,4}")


def _normalize_digits(value: str) -> str:
    nfkc = unicodedata.normalize("NFKC", value)
    return re.sub(r"\D", "", nfkc)


def extract_invoice_numbers(transcript: str) -> list[str]:
    """Scan full OCR transcript for Japanese Qualified Invoice numbers (T + 13 digits)."""
    normalized = unicodedata.normalize("NFKC", transcript or "")
    return list(dict.fromkeys(_INVOICE_PATTERN.findall(normalized)))


def extract_phone_numbers(transcript: str) -> list[str]:
    """Extract normalized digit-only Japanese phone numbers from full OCR transcript."""
    normalized = unicodedata.normalize("NFKC", transcript or "")
    # Strip Qualified Invoice numbers (T + 13 digits) first so trailing zeros never match as phones.
    without_invoices = _INVOICE_PATTERN.sub(" ", normalized)
    candidates: list[str] = []
    for raw_match in _PHONE_PATTERN.findall(without_invoices):
        digits = _normalize_digits(raw_match)
        if 9 <= len(digits) <= 11:
            candidates.append(digits)
    return list(dict.fromkeys(candidates))


def match_store_from_transcript(
    transcript: str,
    stores: Iterable[StoreEntry],
) -> StoreMatch | None:
    """Match a store in strict priority order: invoice number -> phone -> name/alias."""
    # Skip special fallback entries (e.g., ZzOther_その他, ZzNoReceipt_レシート無し).
    store_list = [store for store in stores if not store.is_special]
    if not transcript.strip() or not store_list:
        return None

    # 1. Qualified Invoice Registration Number (highest confidence)
    invoice_numbers = set(extract_invoice_numbers(transcript))
    for store in store_list:
        if store.invoice_number and store.invoice_number in invoice_numbers:
            return StoreMatch(
                store_id=store.store_id,
                canonical_name=store.canonical_name,
                matched_by="invoice_number",
                matched_value=store.invoice_number,
            )

    # 2. Phone number fallback
    phone_numbers = set(extract_phone_numbers(transcript))
    for store in store_list:
        store_phone = _normalize_digits(store.phone_number)
        if store_phone and store_phone in phone_numbers:
            return StoreMatch(
                store_id=store.store_id,
                canonical_name=store.canonical_name,
                matched_by="phone_number",
                matched_value=store_phone,
            )

    # 3. Canonical name or learned alias substring match
    normalized_text = unicodedata.normalize("NFKC", transcript).casefold()
    for store in store_list:
        canonical = unicodedata.normalize("NFKC", store.canonical_name).strip()
        if canonical and canonical.casefold() in normalized_text:
            return StoreMatch(
                store_id=store.store_id,
                canonical_name=store.canonical_name,
                matched_by="canonical_name",
                matched_value=store.canonical_name,
            )
        for alias in store.aliases:
            cleaned_alias = unicodedata.normalize("NFKC", alias).strip()
            if cleaned_alias and cleaned_alias.casefold() in normalized_text:
                return StoreMatch(
                    store_id=store.store_id,
                    canonical_name=store.canonical_name,
                    matched_by="alias",
                    matched_value=alias,
                )

    return None
