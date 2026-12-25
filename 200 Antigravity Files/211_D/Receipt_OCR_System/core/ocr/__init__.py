"""Receipt and non-receipt document OCR models, LM Studio VLM client, and run log."""

from core.ocr.image_prep import compute_sha256, prepare_image_for_vlm
from core.ocr.lm_studio import (
    LmStudioClient,
    LmStudioError,
    LoadedModelInfo,
    RawReceiptVlmPayload,
    ReceiptVlmOutcome,
    build_receipt_ocr_result,
    detect_loaded_model,
    encode_image_to_data_url,
    parse_receipt_vlm_json,
)
from core.ocr.models import DocumentOcrResult, ReceiptOcrResult
from core.ocr.run_log import OcrRunLogEntry, append_run_log, make_utc_timestamp, read_run_log
from core.ocr.tax_guard import calculate_max_plausible_tax, deduplicate_and_guard_tax

__all__ = [
    "DocumentOcrResult",
    "LmStudioClient",
    "LmStudioError",
    "LoadedModelInfo",
    "OcrRunLogEntry",
    "RawReceiptVlmPayload",
    "ReceiptOcrResult",
    "ReceiptVlmOutcome",
    "append_run_log",
    "build_receipt_ocr_result",
    "calculate_max_plausible_tax",
    "compute_sha256",
    "deduplicate_and_guard_tax",
    "detect_loaded_model",
    "encode_image_to_data_url",
    "make_utc_timestamp",
    "parse_receipt_vlm_json",
    "prepare_image_for_vlm",
    "read_run_log",
]
