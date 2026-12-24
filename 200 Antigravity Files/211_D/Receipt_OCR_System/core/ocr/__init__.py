"""Receipt and non-receipt document OCR models, image prep, and tax sanity guardrails."""

from core.ocr.image_prep import compute_sha256, prepare_image_for_vlm
from core.ocr.models import DocumentOcrResult, ReceiptOcrResult
from core.ocr.tax_guard import calculate_max_plausible_tax, deduplicate_and_guard_tax

__all__ = [
    "DocumentOcrResult",
    "ReceiptOcrResult",
    "calculate_max_plausible_tax",
    "compute_sha256",
    "deduplicate_and_guard_tax",
    "prepare_image_for_vlm",
]
