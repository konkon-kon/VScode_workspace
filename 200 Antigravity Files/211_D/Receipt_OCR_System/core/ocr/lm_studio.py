"""Local LM Studio OpenAI-compatible VLM client for receipt and document OCR."""

from __future__ import annotations

import base64
import io
import json
import re
import time
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import requests
from PIL import Image
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from core.matching import extract_invoice_numbers, extract_phone_numbers
from core.ocr.image_prep import DEFAULT_MAX_LONG_EDGE, compute_sha256, prepare_image_for_vlm
from core.ocr.models import DocumentOcrResult, ReceiptOcrResult
from core.ocr.tax_guard import calculate_max_plausible_tax, deduplicate_and_guard_tax

_CODE_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_RATE_DIGITS_RE = re.compile(r"\d+")

RECEIPT_SYSTEM_PROMPT = (
    "You are a precise Japanese receipt OCR extractor. "
    "Return ONE valid JSON object only, with no markdown prose. "
    "Transcribe every visible line verbatim into raw_transcript. "
    "Use null for any field that is missing or unreadable — never guess or calculate numbers. "
    "Schema: {"
    '"raw_transcript": string, '
    '"receipt_date": "YYYY-MM-DD" or null, '
    '"store_name_raw": string or null, '
    '"total_amount": integer or null, '
    '"tax_total": integer or null, '
    '"tax_candidates": [integer], '
    '"taxable_gross_by_rate": {"10": integer, "8": integer}, '
    '"tax_by_rate": {"10": integer, "8": integer}, '
    '"non_taxable_amount": integer or null'
    "}."
)

DOCUMENT_SYSTEM_PROMPT = (
    "You are a precise Japanese document OCR extractor. "
    "Return ONE valid JSON object only with keys "
    '"raw_ocr_text" (verbatim text preserving line breaks) and '
    '"transcript" (clean readable transcript). '
    "Do not invent missing text."
)


class LmStudioError(RuntimeError):
    """Raised when LM Studio is unreachable, returns an HTTP error, or has no loaded model."""


@dataclass(frozen=True)
class LoadedModelInfo:
    """Metadata for the currently loaded model reported by LM Studio."""

    model_id: str
    state: str
    model_type: str = ""
    quantization: str = ""
    max_context_length: int | None = None


class RawReceiptVlmPayload(BaseModel):
    """Raw structured fields extracted by the VLM before deterministic validation."""

    model_config = ConfigDict(extra="ignore")

    raw_transcript: str = ""
    receipt_date: str | None = None
    store_name_raw: str | None = None
    total_amount: int | None = None
    tax_total: int | None = None
    tax_candidates: list[int] = Field(default_factory=list)
    taxable_gross_by_rate: dict[str, int] = Field(default_factory=dict)
    tax_by_rate: dict[str, int] = Field(default_factory=dict)
    non_taxable_amount: int | None = None


@dataclass(frozen=True)
class ReceiptVlmOutcome:
    """Receipt extraction output paired with telemetry metadata for run_log.py."""

    result: ReceiptOcrResult
    model_id: str
    quantization: str
    latency_ms: int
    json_valid: bool
    tax_check_passed: bool
    raw_response_text: str


def _normalize_base_url(base_url: str) -> str:
    return base_url.strip().rstrip("/")


def _model_info_from_v0_entry(entry: dict[str, Any]) -> LoadedModelInfo:
    quant = entry.get("quantization")
    quant_str = quant if isinstance(quant, str) else ""
    max_ctx = entry.get("max_context_length")
    max_ctx_int = max_ctx if isinstance(max_ctx, int) else None
    return LoadedModelInfo(
        model_id=str(entry.get("id", "")),
        state=str(entry.get("state", "")),
        model_type=str(entry.get("type", "")),
        quantization=quant_str,
        max_context_length=max_ctx_int,
    )


def _is_vision_model(entry: dict[str, Any]) -> bool:
    model_type = str(entry.get("type", "")).lower()
    if "vlm" in model_type:
        return True
    capabilities = entry.get("capabilities")
    return isinstance(capabilities, list) and "vision" in [
        str(item).lower() for item in capabilities
    ]


def _pick_loaded_model_from_v0(data: list[dict[str, Any]]) -> LoadedModelInfo | None:
    loaded = [
        entry
        for entry in data
        if str(entry.get("state", "")).lower() == "loaded" and entry.get("id")
    ]
    if not loaded:
        return None
    for entry in loaded:
        if _is_vision_model(entry):
            return _model_info_from_v0_entry(entry)
    return _model_info_from_v0_entry(loaded[0])


def _get_json(
    http: requests.Session | Any,
    url: str,
    timeout_seconds: float,
) -> tuple[int, dict[str, Any]]:
    try:
        response = http.get(url, timeout=timeout_seconds)
    except requests.RequestException as exc:
        raise LmStudioError(
            f"Cannot connect to LM Studio at {url}: {exc}. "
            "Start LM Studio Local Server and load a vision model."
        ) from exc

    if response.status_code == 404:
        return 404, {}
    if response.status_code >= 400:
        raise LmStudioError(
            f"LM Studio returned HTTP {response.status_code} for {url}: {response.text[:200]}"
        )
    try:
        payload = response.json()
    except ValueError as exc:
        raise LmStudioError(f"LM Studio returned non-JSON response from {url}: {exc}") from exc
    if not isinstance(payload, dict):
        raise LmStudioError(f"LM Studio returned unexpected payload type from {url}.")
    return response.status_code, payload


def detect_loaded_model(
    base_url: str,
    timeout_seconds: float = 5.0,
    session: requests.Session | None = None,
) -> LoadedModelInfo:
    """Detect the currently loaded VLM via /api/v0/models with /v1/models fallback."""
    http = session if session is not None else requests
    root = _normalize_base_url(base_url)

    v0_url = f"{root}/api/v0/models"
    status, v0_payload = _get_json(http, v0_url, timeout_seconds)
    v0_data = v0_payload.get("data") if status != 404 else None
    if isinstance(v0_data, list):
        picked = _pick_loaded_model_from_v0(
            [entry for entry in v0_data if isinstance(entry, dict)]
        )
        if picked is not None:
            return picked

    v1_url = f"{root}/v1/models"
    v1_status, v1_payload = _get_json(http, v1_url, timeout_seconds)
    v1_data = v1_payload.get("data") if v1_status != 404 else None
    if isinstance(v1_data, list):
        for entry in v1_data:
            if isinstance(entry, dict) and entry.get("id"):
                return LoadedModelInfo(model_id=str(entry["id"]), state="loaded")

    raise LmStudioError(
        f"No loaded model found in LM Studio at {root}. "
        "Load a vision-language model (VLM) in LM Studio and try again."
    )


def encode_image_to_data_url(image: Image.Image, jpeg_quality: int = 88) -> str:
    """Encode a PIL image as a base64 JPEG data URL for OpenAI-compatible vision APIs."""
    buffer = io.BytesIO()
    rgb_image = image.convert("RGB") if image.mode != "RGB" else image
    rgb_image.save(buffer, format="JPEG", quality=jpeg_quality)
    encoded = base64.b64encode(buffer.getvalue()).decode("ascii")
    return f"data:image/jpeg;base64,{encoded}"


def _extract_json_object_text(raw_text: str) -> str | None:
    stripped = _CODE_FENCE_RE.sub("", raw_text.strip()).strip()
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start == -1 or end == -1 or end <= start:
        return None
    return stripped[start : end + 1]


def parse_receipt_vlm_json(raw_text: str) -> tuple[RawReceiptVlmPayload | None, bool]:
    """Parse VLM text into RawReceiptVlmPayload without crashing on malformed output."""
    json_slice = _extract_json_object_text(raw_text)
    if json_slice is None:
        return None, False

    try:
        decoded = json.loads(json_slice)
    except ValueError:
        return None, False

    if not isinstance(decoded, dict):
        return None, False

    try:
        payload = RawReceiptVlmPayload.model_validate(decoded)
    except ValidationError:
        return None, False

    return payload, True


def _parse_iso_date(raw_date: str | None) -> date | None:
    if not raw_date:
        return None
    cleaned = raw_date.strip()
    if not cleaned:
        return None
    try:
        return date.fromisoformat(cleaned)
    except ValueError:
        return None


def _parse_rate_map(raw_map: dict[str, int]) -> dict[int, int]:
    parsed: dict[int, int] = {}
    for key, value in raw_map.items():
        match = _RATE_DIGITS_RE.search(str(key))
        if match is None or value < 0:
            continue
        parsed[int(match.group(0))] = int(value)
    return parsed


def build_receipt_ocr_result(
    source_filename: str,
    sha256: str,
    payload: RawReceiptVlmPayload | None,
    raw_response_text: str,
    max_tax_rate_percent: int,
) -> tuple[ReceiptOcrResult, bool]:
    """Convert raw VLM output into typed ReceiptOcrResult using deterministic Python rules."""
    raw_transcript = (
        payload.raw_transcript if payload and payload.raw_transcript else raw_response_text
    ).strip()

    invoices = extract_invoice_numbers(raw_transcript)
    phones = extract_phone_numbers(raw_transcript)
    invoice_number = invoices[0] if invoices else ""
    phone_number = phones[0] if phones else ""

    if payload is None:
        result = ReceiptOcrResult(
            source_filename=source_filename,
            sha256=sha256,
            raw_transcript=raw_transcript,
            invoice_number=invoice_number,
            phone_number=phone_number,
        )
        return result, False

    total_amount = payload.total_amount if payload.total_amount and payload.total_amount > 0 else 0
    taxable_gross_by_rate = _parse_rate_map(payload.taxable_gross_by_rate)
    tax_by_rate = _parse_rate_map(payload.tax_by_rate)
    non_taxable = (
        payload.non_taxable_amount
        if payload.non_taxable_amount and payload.non_taxable_amount > 0
        else 0
    )

    candidates: list[int] = []
    if payload.tax_total is not None and payload.tax_total > 0:
        candidates.append(payload.tax_total)
    candidates.extend(value for value in payload.tax_candidates if value > 0)
    candidates.extend(value for value in tax_by_rate.values() if value > 0)

    guarded_tax = deduplicate_and_guard_tax(candidates, total_amount, max_tax_rate_percent)
    max_plausible = calculate_max_plausible_tax(total_amount, max_tax_rate_percent)
    reported_tax_ok = payload.tax_total is None or payload.tax_total <= max_plausible
    tax_check_passed = guarded_tax <= max_plausible and reported_tax_ok

    result = ReceiptOcrResult(
        source_filename=source_filename,
        sha256=sha256,
        raw_transcript=raw_transcript,
        receipt_date=_parse_iso_date(payload.receipt_date),
        store_name_raw=(payload.store_name_raw or "").strip(),
        invoice_number=invoice_number,
        phone_number=phone_number,
        total_amount=total_amount,
        tax_total=guarded_tax,
        taxable_gross_by_rate=taxable_gross_by_rate,
        tax_by_rate=tax_by_rate,
        non_taxable_amount=non_taxable,
    )
    return result, tax_check_passed


def _parse_document_response(raw_text: str) -> tuple[str, str]:
    json_slice = _extract_json_object_text(raw_text)
    if json_slice is not None:
        try:
            decoded = json.loads(json_slice)
        except ValueError:
            decoded = None
        if isinstance(decoded, dict):
            raw_ocr = str(decoded.get("raw_ocr_text") or "").strip()
            transcript = str(decoded.get("transcript") or raw_ocr).strip()
            if raw_ocr or transcript:
                return raw_ocr or transcript, transcript or raw_ocr

    cleaned = raw_text.strip()
    return cleaned, cleaned


class LmStudioClient:
    """Thin client talking to LM Studio's local OpenAI-compatible HTTP server."""

    def __init__(
        self,
        base_url: str,
        timeout_seconds: float = 120.0,
        session: requests.Session | None = None,
    ) -> None:
        self.base_url = _normalize_base_url(base_url)
        self.timeout_seconds = timeout_seconds
        self._session = session

    def detect_model(self) -> LoadedModelInfo:
        return detect_loaded_model(self.base_url, timeout_seconds=5.0, session=self._session)

    def _chat_completion_with_image(
        self,
        model_id: str,
        system_prompt: str,
        user_prompt: str,
        data_url: str,
        image_path: Path,
    ) -> str:
        http: Any = self._session if self._session is not None else requests
        url = f"{self.base_url}/v1/chat/completions"
        body = {
            "model": model_id,
            "temperature": 0.0,
            "messages": [
                {"role": "system", "content": system_prompt},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_prompt},
                        {"type": "image_url", "image_url": {"url": data_url}},
                    ],
                },
            ],
        }
        try:
            response = http.post(url, json=body, timeout=self.timeout_seconds)
        except requests.RequestException as exc:
            raise LmStudioError(
                f"OCR request failed for {image_path.name} at {url}: {exc}"
            ) from exc

        if response.status_code >= 400:
            raise LmStudioError(
                f"LM Studio returned HTTP {response.status_code} for {image_path.name}: "
                f"{response.text[:200]}"
            )

        try:
            data = response.json()
            content = data["choices"][0]["message"]["content"]
        except (ValueError, KeyError, IndexError, TypeError) as exc:
            raise LmStudioError(
                f"Unexpected chat completion response for {image_path.name} from {url}: {exc}"
            ) from exc

        return content if isinstance(content, str) else json.dumps(content, ensure_ascii=False)

    def extract_receipt(
        self,
        image_path: Path,
        max_tax_rate_percent: int,
        model_info: LoadedModelInfo | None = None,
        max_long_edge: int = DEFAULT_MAX_LONG_EDGE,
    ) -> ReceiptVlmOutcome:
        """Run VLM extraction on one receipt image and apply deterministic tax guards."""
        sha256 = compute_sha256(image_path)
        prepared = prepare_image_for_vlm(image_path, max_long_edge=max_long_edge)
        data_url = encode_image_to_data_url(prepared)
        active_model = model_info if model_info is not None else self.detect_model()

        started = time.perf_counter()
        raw_response = self._chat_completion_with_image(
            model_id=active_model.model_id,
            system_prompt=RECEIPT_SYSTEM_PROMPT,
            user_prompt="Extract all fields and verbatim text from this Japanese receipt.",
            data_url=data_url,
            image_path=image_path,
        )
        latency_ms = max(0, round((time.perf_counter() - started) * 1000))

        payload, json_valid = parse_receipt_vlm_json(raw_response)
        result, tax_check_passed = build_receipt_ocr_result(
            source_filename=image_path.name,
            sha256=sha256,
            payload=payload,
            raw_response_text=raw_response,
            max_tax_rate_percent=max_tax_rate_percent,
        )
        return ReceiptVlmOutcome(
            result=result,
            model_id=active_model.model_id,
            quantization=active_model.quantization,
            latency_ms=latency_ms,
            json_valid=json_valid,
            tax_check_passed=tax_check_passed,
            raw_response_text=raw_response,
        )

    def extract_document(
        self,
        image_path: Path,
        model_info: LoadedModelInfo | None = None,
        max_long_edge: int = DEFAULT_MAX_LONG_EDGE,
    ) -> DocumentOcrResult:
        """Run Tab 5 non-receipt document OCR returning raw OCR text and transcript."""
        sha256 = compute_sha256(image_path)
        prepared = prepare_image_for_vlm(image_path, max_long_edge=max_long_edge)
        data_url = encode_image_to_data_url(prepared)
        active_model = model_info if model_info is not None else self.detect_model()

        raw_response = self._chat_completion_with_image(
            model_id=active_model.model_id,
            system_prompt=DOCUMENT_SYSTEM_PROMPT,
            user_prompt="Transcribe this Japanese document image faithfully.",
            data_url=data_url,
            image_path=image_path,
        )
        raw_ocr_text, transcript = _parse_document_response(raw_response)
        return DocumentOcrResult(
            source_filename=image_path.name,
            sha256=sha256,
            raw_ocr_text=raw_ocr_text,
            transcript=transcript,
        )
