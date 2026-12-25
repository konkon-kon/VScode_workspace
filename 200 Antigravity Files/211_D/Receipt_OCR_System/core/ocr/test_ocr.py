"""Colocated tests for core.ocr (image prep, tax guard, LM Studio client, and run log)."""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest
import requests
from PIL import Image

from core.ocr import (
    LmStudioClient,
    LmStudioError,
    LoadedModelInfo,
    OcrRunLogEntry,
    append_run_log,
    build_receipt_ocr_result,
    calculate_max_plausible_tax,
    compute_sha256,
    deduplicate_and_guard_tax,
    detect_loaded_model,
    make_utc_timestamp,
    parse_receipt_vlm_json,
    prepare_image_for_vlm,
    read_run_log,
)


class _FakeResponse:
    def __init__(self, status_code: int, payload: Any, text: str = "") -> None:
        self.status_code = status_code
        self._payload = payload
        self.text = text or json.dumps(payload, ensure_ascii=False)

    def json(self) -> Any:
        return self._payload


class _FakeSession:
    def __init__(
        self,
        get_responses: dict[str, _FakeResponse] | None = None,
        post_response: _FakeResponse | None = None,
    ) -> None:
        self._get_responses = get_responses or {}
        self._post_response = post_response
        self.last_post_body: dict[str, Any] | None = None

    def get(self, url: str, timeout: float = 5.0) -> _FakeResponse:
        response = self._get_responses.get(url)
        if response is None:
            raise requests.ConnectionError(f"Unmocked GET {url}")
        return response

    def post(self, url: str, json: dict[str, Any], timeout: float = 120.0) -> _FakeResponse:
        self.last_post_body = json
        if self._post_response is None:
            raise requests.ConnectionError(f"Unmocked POST {url}")
        return self._post_response


def test_tax_guard_matches_documented_formula_for_10_percent_profile() -> None:
    assert calculate_max_plausible_tax(total_amount=1100, max_tax_rate_percent=10) == 101
    assert calculate_max_plausible_tax(total_amount=0, max_tax_rate_percent=10) == 0


def test_deduplicate_and_guard_tax_prevents_double_counting() -> None:
    # Duplicate tax lines on the same receipt (e.g., Fresco summary repeat)
    assert deduplicate_and_guard_tax([80, 80], total_amount=1080, max_tax_rate_percent=10) == 80
    # Separate 8% + 10% tax amounts that stay within plausible bound
    assert deduplicate_and_guard_tax([40, 50], total_amount=1100, max_tax_rate_percent=10) == 90
    # Total tax + component both captured -> falls back to largest plausible value
    assert deduplicate_and_guard_tax([90, 40, 50], total_amount=1100, max_tax_rate_percent=10) == 90


def test_prepare_image_resizes_long_edge_and_hashes_file(tmp_path: Path) -> None:
    image_path = tmp_path / "tall_receipt.jpg"
    Image.new("RGB", (1000, 3000), color="white").save(image_path)

    digest = compute_sha256(image_path)
    resized = prepare_image_for_vlm(image_path, max_long_edge=1500)

    assert len(digest) == 64
    assert resized.size == (500, 1500)


def test_detect_loaded_model_prefers_vlm_and_falls_back_to_v1_models() -> None:
    v0_session = _FakeSession(
        get_responses={
            "http://127.0.0.1:1234/api/v0/models": _FakeResponse(
                200,
                {
                    "data": [
                        {"id": "text-llm", "type": "llm", "state": "loaded"},
                        {"id": "unloaded-vlm", "type": "vlm", "state": "not-loaded"},
                        {
                            "id": "qwen2.5-vl-7b",
                            "type": "vlm",
                            "state": "loaded",
                            "quantization": "Q4_K_M",
                            "max_context_length": 8192,
                        },
                    ]
                },
            )
        }
    )
    info = detect_loaded_model("http://127.0.0.1:1234", session=v0_session)  # type: ignore[arg-type]
    assert info == LoadedModelInfo(
        model_id="qwen2.5-vl-7b",
        state="loaded",
        model_type="vlm",
        quantization="Q4_K_M",
        max_context_length=8192,
    )

    fallback_session = _FakeSession(
        get_responses={
            "http://127.0.0.1:1234/api/v0/models": _FakeResponse(404, {}),
            "http://127.0.0.1:1234/v1/models": _FakeResponse(
                200, {"data": [{"id": "fallback-vision"}]}
            ),
        }
    )
    fallback_info = detect_loaded_model(
        "http://127.0.0.1:1234",
        session=fallback_session,  # type: ignore[arg-type]
    )
    assert fallback_info.model_id == "fallback-vision"

    empty_session = _FakeSession(
        get_responses={
            "http://127.0.0.1:1234/api/v0/models": _FakeResponse(200, {"data": []}),
            "http://127.0.0.1:1234/v1/models": _FakeResponse(200, {"data": []}),
        }
    )
    with pytest.raises(LmStudioError, match="No loaded model found"):
        detect_loaded_model("http://127.0.0.1:1234", session=empty_session)  # type: ignore[arg-type]


def test_parse_receipt_vlm_json_handles_fences_nulls_and_bad_output() -> None:
    fenced = (
        "```json\n"
        '{"raw_transcript": "バロー 合計 1080", "receipt_date": null, '
        '"total_amount": 1080, "tax_total": null}\n'
        "```"
    )
    payload, valid = parse_receipt_vlm_json(fenced)
    assert valid is True
    assert payload is not None
    assert payload.receipt_date is None
    assert payload.tax_total is None
    assert payload.total_amount == 1080

    bad_payload, bad_valid = parse_receipt_vlm_json("Sorry, I cannot read this image.")
    assert bad_payload is None
    assert bad_valid is False


def test_build_receipt_ocr_result_extracts_ids_and_guards_tax() -> None:
    raw_json = json.dumps(
        {
            "raw_transcript": "バロー 登録番号 T8200001031520 TEL 0748-36-2630 合計 1100",
            "receipt_date": "2026-12-25",
            "store_name_raw": "Valer®",
            "total_amount": 1100,
            "tax_total": 100,
            "tax_candidates": [100, 100],
            "taxable_gross_by_rate": {"10%": 1100},
            "tax_by_rate": {"10%": 100},
        },
        ensure_ascii=False,
    )
    payload, valid = parse_receipt_vlm_json(raw_json)
    assert valid is True

    result, tax_ok = build_receipt_ocr_result(
        source_filename="receipt.jpg",
        sha256="b" * 64,
        payload=payload,
        raw_response_text=raw_json,
        max_tax_rate_percent=10,
    )
    assert tax_ok is True
    assert result.receipt_date == date(2026, 12, 25)
    assert result.invoice_number == "T8200001031520"
    assert result.phone_number == "0748362630"
    assert result.tax_total == 100
    assert result.taxable_gross_by_rate == {10: 1100}
    assert result.tax_by_rate == {10: 100}

    bad_date_payload, _ = parse_receipt_vlm_json('{"receipt_date": "not-a-date", "tax_total": 500}')
    bad_result, bad_tax_ok = build_receipt_ocr_result(
        source_filename="receipt.jpg",
        sha256="c" * 64,
        payload=bad_date_payload,
        raw_response_text="",
        max_tax_rate_percent=10,
    )
    assert bad_result.receipt_date is None
    assert bad_result.tax_total == 0
    assert bad_tax_ok is False


def test_lm_studio_client_extract_receipt_and_document(tmp_path: Path) -> None:
    image_path = tmp_path / "sample.jpg"
    Image.new("RGB", (400, 600), color="white").save(image_path)

    model = LoadedModelInfo(model_id="qwen-vl", state="loaded", model_type="vlm", quantization="Q4")
    receipt_session = _FakeSession(
        post_response=_FakeResponse(
            200,
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "raw_transcript": "アルプラザ T3160001008726 合計 550",
                                    "receipt_date": "2026-12-20",
                                    "store_name_raw": "Al Plaza",
                                    "total_amount": 550,
                                    "tax_total": 50,
                                },
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            },
        )
    )
    client = LmStudioClient("http://127.0.0.1:1234", session=receipt_session)  # type: ignore[arg-type]
    outcome = client.extract_receipt(image_path, max_tax_rate_percent=10, model_info=model)
    assert outcome.json_valid is True
    assert outcome.tax_check_passed is True
    assert outcome.model_id == "qwen-vl"
    assert outcome.quantization == "Q4"
    assert outcome.result.invoice_number == "T3160001008726"
    assert outcome.result.total_amount == 550

    doc_session = _FakeSession(
        post_response=_FakeResponse(
            200,
            {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {"raw_ocr_text": "契約書\n更新日", "transcript": "契約書 更新日"},
                                ensure_ascii=False,
                            )
                        }
                    }
                ]
            },
        )
    )
    doc_client = LmStudioClient("http://127.0.0.1:1234", session=doc_session)  # type: ignore[arg-type]
    doc_result = doc_client.extract_document(image_path, model_info=model)
    assert doc_result.raw_ocr_text == "契約書\n更新日"
    assert doc_result.transcript == "契約書 更新日"


def test_run_log_appends_privacy_safe_jsonl_metadata(tmp_path: Path) -> None:
    log_path = tmp_path / "logs" / "ocr_runs.jsonl"
    entry = OcrRunLogEntry(
        timestamp=make_utc_timestamp(),
        model="qwen2.5-vl-7b",
        quantization="Q4_K_M",
        latency_ms=1420,
        json_valid=True,
        tax_check_passed=True,
        store_matched_by="invoice_number",
        human_corrected=True,
        corrected_fields=("receipt_date",),
    )

    append_run_log(log_path, entry)
    raw = log_path.read_text(encoding="utf-8")
    decoded = json.loads(raw.strip())
    assert set(decoded.keys()) == {
        "timestamp",
        "model",
        "quantization",
        "latency_ms",
        "json_valid",
        "tax_check_passed",
        "store_matched_by",
        "human_corrected",
        "corrected_fields",
    }

    loaded = read_run_log(log_path)
    assert loaded == [entry]
    assert read_run_log(tmp_path / "missing.jsonl") == []
