"""Colocated tests for web dual-mode switching, FastAPI routes, and CLI --data-dir."""

from __future__ import annotations

import io
import json
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from PIL import Image

from core.masters import FileMasterRepository
from core.ocr import (
    DocumentOcrResult,
    LmStudioError,
    LoadedModelInfo,
    ReceiptOcrResult,
    ReceiptVlmOutcome,
)
from core.settings import load_settings
from web import ReceiptAppService, UiMode, create_app, resolve_ui_mode
from web.__main__ import parse_args


class _FakeLmClient:
    def __init__(self, online: bool = True) -> None:
        self.online = online

    def detect_model(self) -> LoadedModelInfo:
        if not self.online:
            raise LmStudioError("LM Studio is offline.")
        return LoadedModelInfo(
            model_id="test-vlm",
            state="loaded",
            model_type="vlm",
            quantization="Q4_K_M",
        )

    def extract_receipt(
        self,
        image_path: Path,
        max_tax_rate_percent: int,
        model_info: LoadedModelInfo | None = None,
    ) -> ReceiptVlmOutcome:
        from datetime import date

        from core.ocr import compute_sha256

        return ReceiptVlmOutcome(
            result=ReceiptOcrResult(
                source_filename=image_path.name,
                sha256=compute_sha256(image_path),
                raw_transcript="Valer® 登録番号 T8200001031520 合計 1100",
                receipt_date=date(2026, 12, 25),
                store_name_raw="Valer®",
                invoice_number="T8200001031520",
                total_amount=1100,
                tax_total=100,
            ),
            model_id="test-vlm",
            quantization="Q4_K_M",
            latency_ms=250,
            json_valid=True,
            tax_check_passed=True,
            raw_response_text=json.dumps({"total_amount": 1100}),
        )

    def extract_document(self, image_path: Path) -> DocumentOcrResult:
        from core.ocr import compute_sha256

        return DocumentOcrResult(
            source_filename=image_path.name,
            sha256=compute_sha256(image_path),
            raw_ocr_text="契約書\n更新期限 2027-03-31",
            transcript="契約書 更新期限 2027-03-31",
        )


def _make_jpeg_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (300, 450), color="white").save(buf, format="JPEG")
    return buf.getvalue()


def _build_test_client(
    tmp_path: Path,
    online: bool = True,
    dirty_store_key: bool = False,
) -> tuple[TestClient, ReceiptAppService]:
    coa = tmp_path / "COA.txt"
    coa.write_text("2325\t食料品費\n1899\t事業主借\n", encoding="utf-8")
    store_key = "HarmonyYakkyoku_八一モ二一薬局" if dirty_store_key else "Valor_バロー"
    store = tmp_path / "Store.txt"
    store.write_text(f"{store_key} : | T8200001031520 | valo\n", encoding="utf-8")

    settings = load_settings(env_file=tmp_path / "missing.env", cli_data_dir=tmp_path / "data")
    masters = FileMasterRepository(coa_file_path=coa, store_alias_file_path=store)
    service = ReceiptAppService(
        settings=settings,
        masters=masters,
        lm_client=_FakeLmClient(online=online),  # type: ignore[arg-type]
    )
    app = create_app(service)
    return TestClient(app), service


def test_full_mode_shows_admin_tabs_and_document_ocr() -> None:
    config = resolve_ui_mode("full")

    assert config.mode == UiMode.FULL
    assert "store_alias_manager" in config.visible_tabs
    assert "accounting_format_editor" in config.visible_tabs
    assert "document_ocr" in config.visible_tabs
    assert config.default_combined_tax is False


def test_simple_mode_hides_admin_tabs_and_defaults_to_combined_tax() -> None:
    config = resolve_ui_mode("simple")

    assert config.mode == UiMode.SIMPLE
    assert "store_alias_manager" not in config.visible_tabs
    assert "accounting_format_editor" not in config.visible_tabs
    assert "inbox_ocr" in config.visible_tabs
    assert "side_by_side_review" in config.visible_tabs
    assert config.default_combined_tax is True


def test_html_modes_and_status_surface_warnings_and_offline_lm(tmp_path: Path) -> None:
    client, _ = _build_test_client(tmp_path, online=False, dirty_store_key=True)

    full_html = client.get("/?mode=full")
    assert full_html.status_code == 200
    assert "3. 店舗・勘定科目マスター" in full_html.text
    assert "Tab 5. ドキュメントOCR" in full_html.text

    simple_html = client.get("/?mode=simple")
    assert simple_html.status_code == 200
    assert "3. 店舗・勘定科目マスター" not in simple_html.text
    assert "Tab 5. ドキュメントOCR" in simple_html.text

    status: dict[str, Any] = client.get("/api/status").json()
    assert status["lm_studio"]["connected"] is False
    assert status["data_dir_source"] == "cli --data-dir"
    assert len(status["warnings"]) == 1


def test_end_to_end_receipt_workflow_alias_archive_export_and_doc_ocr(tmp_path: Path) -> None:
    client, service = _build_test_client(tmp_path, online=True)
    jpg_bytes = _make_jpeg_bytes()

    # Upload & run OCR
    up = client.post(
        "/api/inbox/upload",
        files={"file": ("sample.jpg", jpg_bytes, "image/jpeg")},
    )
    assert up.status_code == 200

    ocr = client.post("/api/inbox/run-ocr")
    assert ocr.status_code == 200
    assert ocr.json()["processed"] == 1
    assert service.run_log_path.is_file()

    # Fetch receipt & image
    receipts = client.get("/api/receipts").json()
    assert len(receipts) == 1
    receipt_id = receipts[0]["receipt_id"]
    assert receipts[0]["matched_store_id"] == "Valor_バロー"
    assert client.get(f"/api/receipts/{receipt_id}/image").status_code == 200

    # Add highlighted alias and verify hot-reload
    alias_res = client.post(
        "/api/masters/stores/Valor_バロー/aliases",
        json={"raw_alias": "Valer®"},
    )
    assert alias_res.status_code == 200
    assert alias_res.json()["added_alias"] == "Valer®"

    # Approve & archive (EXIF JPG + 2-page PDF + _done move)
    approved = client.post(
        f"/api/receipts/{receipt_id}/approve",
        json={
            "receipt_date_iso": "2026-12-25",
            "matched_store_id": "Valor_バロー",
            "total_amount": 1100,
            "tax_total": 100,
            "book_label": "BIS",
            "invoice_number": "T8200001031520",
            "debit_account_code": "2325",
            "debit_account_name": "食料品費",
            "credit_account_code": "1899",
            "credit_account_name": "事業主借",
            "memo": "テスト購入",
        },
    )
    assert approved.status_code == 200
    saved = approved.json()
    assert saved["status"] == "human_approved"
    assert Path(saved["archived_jpg_path"]).is_file()
    assert Path(saved["archived_pdf_path"]).is_file()
    assert (service.done_dir / "sample.jpg").is_file()

    # Export CP932 Wakuwaku CSV
    csv_res = client.post(
        "/api/export/csv",
        json={"profile_id": "wakuwaku_ranran", "mark_exported": True},
    )
    assert csv_res.status_code == 200
    csv_text = csv_res.content.decode("cp932")
    assert "食料品費" in csv_text
    assert "1100" in csv_text
    assert client.get(f"/api/receipts/{receipt_id}").json()["status"] == "exported"

    # Tab 5 Document OCR
    doc_res = client.post(
        "/api/document-ocr",
        files={"file": ("doc.jpg", jpg_bytes, "image/jpeg")},
    )
    assert doc_res.status_code == 200
    assert "更新期限 2027-03-31" in doc_res.json()["transcript"]


def test_cli_parse_args_accepts_data_dir_and_mode() -> None:
    args = parse_args(["--data-dir", r"C:\Temp\211_D", "--mode", "simple", "--no-browser"])
    assert args.data_dir == Path(r"C:\Temp\211_D")
    assert args.mode == "simple"
    assert args.no_browser is True
