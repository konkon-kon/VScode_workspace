"""FastAPI application unifying Version 1 (?mode=full) and Version 2 (?mode=simple)."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel

from core.masters import AliasValidationError
from core.ocr import LmStudioError
from core.storage import ReceiptReviewUpdate, ReviewStatus
from web.modes import resolve_ui_mode
from web.service import ReceiptAppService

WEB_DIR = Path(__file__).resolve().parent
STATIC_DIR = WEB_DIR / "static"
TEMPLATES_DIR = WEB_DIR / "templates"


class AddAliasRequest(BaseModel):
    raw_alias: str


class ApproveReceiptRequest(BaseModel):
    receipt_date_iso: str
    matched_store_id: str
    total_amount: int
    tax_total: int = 0
    book_label: str = ""
    invoice_number: str = ""
    debit_account_code: str = ""
    debit_account_name: str = ""
    credit_account_code: str = ""
    credit_account_name: str = ""
    memo: str = ""


class ExportCsvRequest(BaseModel):
    profile_id: str
    receipt_ids: list[int] | None = None
    mark_exported: bool = False


def create_app(service: ReceiptAppService) -> FastAPI:
    """Create the local FastAPI app backed by ReceiptAppService."""
    app = FastAPI(title="211_D Receipt AI-OCR System", version="0.1.0")
    app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
    templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

    @app.get("/", response_class=HTMLResponse)
    def index(request: Request, mode: str | None = None) -> HTMLResponse:
        mode_config = resolve_ui_mode(mode)
        return templates.TemplateResponse(
            request=request,
            name="index.html",
            context={
                "mode_config": mode_config,
                "status": service.get_status(),
            },
        )

    @app.get("/api/status")
    def api_status() -> dict[str, Any]:
        return service.get_status()

    @app.get("/api/masters")
    def api_masters() -> dict[str, Any]:
        return service.list_masters_payload()

    @app.post("/api/masters/reload")
    def api_masters_reload() -> dict[str, Any]:
        try:
            return service.reload_masters()
        except Exception as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/masters/stores/{store_id}/aliases")
    def api_add_store_alias(store_id: str, payload: AddAliasRequest) -> dict[str, Any]:
        try:
            return service.add_store_alias(store_id, payload.raw_alias)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except AliasValidationError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/inbox")
    def api_inbox() -> list[dict[str, Any]]:
        return service.list_inbox_files()

    @app.post("/api/inbox/upload")
    async def api_inbox_upload(file: UploadFile = File(...)) -> dict[str, Any]:  # noqa: B008
        content = await file.read()
        try:
            return service.save_inbox_upload(file.filename or "upload.jpg", content)
        except FileExistsError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.post("/api/inbox/run-ocr")
    def api_inbox_run_ocr() -> dict[str, Any]:
        try:
            return service.run_inbox_ocr()
        except LmStudioError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    @app.get("/api/receipts")
    def api_receipts(status: str | None = None) -> list[dict[str, Any]]:
        parsed_status: ReviewStatus | None = None
        if status:
            try:
                parsed_status = ReviewStatus(status)
            except ValueError as exc:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown receipt status {status!r}.",
                ) from exc
        return service.list_receipts_payload(status=parsed_status)

    @app.get("/api/receipts/{receipt_id}")
    def api_receipt_detail(receipt_id: int) -> dict[str, Any]:
        item = service.get_receipt_payload(receipt_id)
        if item is None:
            raise HTTPException(status_code=404, detail=f"Receipt #{receipt_id} not found.")
        return item

    @app.get("/api/receipts/{receipt_id}/image")
    def api_receipt_image(receipt_id: int) -> FileResponse:
        image_path = service.get_receipt_image_path(receipt_id)
        if image_path is None:
            raise HTTPException(
                status_code=404,
                detail=f"Image file for receipt #{receipt_id} not found.",
            )
        return FileResponse(path=image_path)

    @app.post("/api/receipts/{receipt_id}/approve")
    def api_approve_receipt(receipt_id: int, payload: ApproveReceiptRequest) -> dict[str, Any]:
        update = ReceiptReviewUpdate(
            receipt_date_iso=payload.receipt_date_iso,
            matched_store_id=payload.matched_store_id,
            total_amount=payload.total_amount,
            tax_total=payload.tax_total,
            book_label=payload.book_label,
            invoice_number=payload.invoice_number,
            debit_account_code=payload.debit_account_code,
            debit_account_name=payload.debit_account_name,
            credit_account_code=payload.credit_account_code,
            credit_account_name=payload.credit_account_name,
            memo=payload.memo,
        )
        try:
            return service.approve_and_archive_receipt(receipt_id, update)
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @app.get("/api/export/profiles")
    def api_export_profiles() -> list[dict[str, Any]]:
        return service.list_export_profiles_payload()

    @app.post("/api/export/csv")
    def api_export_csv(payload: ExportCsvRequest) -> Response:
        try:
            filename, csv_bytes, media_type = service.export_csv(
                profile_id=payload.profile_id,
                receipt_ids=payload.receipt_ids,
                mark_exported=payload.mark_exported,
            )
        except KeyError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

        return Response(
            content=csv_bytes,
            media_type=media_type,
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    @app.post("/api/document-ocr")
    async def api_document_ocr(file: UploadFile = File(...)) -> dict[str, Any]:  # noqa: B008
        content = await file.read()
        try:
            return service.run_document_ocr(file.filename or "document.jpg", content)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        except LmStudioError as exc:
            raise HTTPException(status_code=503, detail=str(exc)) from exc

    return app
