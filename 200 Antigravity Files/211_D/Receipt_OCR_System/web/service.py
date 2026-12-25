"""Application service coordinating masters, OCR, SQLite, archival, and CSV export."""

from __future__ import annotations

from dataclasses import asdict
from pathlib import Path
from typing import Any

from core.export import (
    ExportProfile,
    JournalExportRow,
    export_rows_to_csv_bytes,
    list_export_profiles,
    load_export_profile,
)
from core.masters import FileMasterRepository, MasterRepository
from core.matching import match_store_from_transcript
from core.ocr import (
    LmStudioClient,
    LmStudioError,
    OcrRunLogEntry,
    append_run_log,
    compute_sha256,
    make_utc_timestamp,
)
from core.settings import AppSettings
from core.storage import (
    ReceiptArchiveMetadata,
    ReceiptRepository,
    ReceiptReviewUpdate,
    ReviewStatus,
    StoredReceipt,
    archive_receipt,
    sanitize_filename_segment,
)

ALLOWED_IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def _serialize_receipt(receipt: StoredReceipt) -> dict[str, Any]:
    return {
        "receipt_id": receipt.receipt_id,
        "sha256": receipt.sha256,
        "source_filename": receipt.source_filename,
        "receipt_date_iso": receipt.receipt_date_iso,
        "store_name_raw": receipt.store_name_raw,
        "matched_store_id": receipt.matched_store_id,
        "total_amount": receipt.total_amount,
        "tax_total": receipt.tax_total,
        "raw_transcript": receipt.raw_transcript,
        "status": receipt.status.value,
        "book_label": receipt.book_label,
        "invoice_number": receipt.invoice_number,
        "debit_account_code": receipt.debit_account_code,
        "debit_account_name": receipt.debit_account_name,
        "credit_account_code": receipt.credit_account_code,
        "credit_account_name": receipt.credit_account_name,
        "memo": receipt.memo,
        "archived_jpg_path": receipt.archived_jpg_path,
        "archived_pdf_path": receipt.archived_pdf_path,
        "archived_jpg_name": Path(receipt.archived_jpg_path).name
        if receipt.archived_jpg_path
        else "",
        "archived_pdf_name": Path(receipt.archived_pdf_path).name
        if receipt.archived_pdf_path
        else "",
    }


def _validate_image_filename(filename: str) -> str:
    base_name = Path(filename or "upload.jpg").name
    suffix = Path(base_name).suffix.lower()
    if suffix not in ALLOWED_IMAGE_EXTENSIONS:
        allowed = ", ".join(sorted(ALLOWED_IMAGE_EXTENSIONS))
        raise ValueError(
            f"Unsupported image file {base_name!r}. Allowed extensions: {allowed}."
        )
    stem = sanitize_filename_segment(Path(base_name).stem) or "receipt"
    return f"{stem}{suffix}"


def _build_unique_inbox_path(inbox_dir: Path, clean_name: str) -> Path:
    inbox_dir.mkdir(parents=True, exist_ok=True)
    candidate = inbox_dir / clean_name
    if not candidate.exists():
        return candidate
    stem = Path(clean_name).stem
    suffix = Path(clean_name).suffix
    for counter in range(2, 1000):
        numbered = inbox_dir / f"{stem}_{counter:02d}{suffix}"
        if not numbered.exists():
            return numbered
    raise FileExistsError(f"Could not find unique filename for {clean_name!r} in {inbox_dir}.")


def _build_journal_summary_lines(update: ReceiptReviewUpdate) -> tuple[str, ...]:
    if not update.debit_account_code and not update.credit_account_code:
        return ()
    debit_part = (
        f"{update.debit_account_code} {update.debit_account_name}".strip() or "(未設定)"
    )
    credit_part = (
        f"{update.credit_account_code} {update.credit_account_name}".strip() or "(未設定)"
    )
    return (f"{debit_part} {update.total_amount} / {credit_part} {update.total_amount}",)


class ReceiptAppService:
    """Thin facade connecting the dual-mode FastAPI web UI to the shared core/ engine."""

    def __init__(
        self,
        settings: AppSettings,
        masters: MasterRepository | None = None,
        receipts: ReceiptRepository | None = None,
        lm_client: LmStudioClient | None = None,
    ) -> None:
        self.settings = settings
        self.masters: MasterRepository = (
            masters
            if masters is not None
            else FileMasterRepository(
                coa_file_path=settings.coa_file_path,
                store_alias_file_path=settings.store_alias_file_path,
            )
        )
        self.receipts: ReceiptRepository = (
            receipts
            if receipts is not None
            else ReceiptRepository(settings.data_dir / "receipts.db")
        )
        self.lm_client: LmStudioClient = (
            lm_client
            if lm_client is not None
            else LmStudioClient(settings.lm_studio_base_url)
        )

        self.inbox_dir = settings.data_dir / "inbox"
        self.done_dir = settings.data_dir / "_done"
        self.archive_jpg_dir = settings.data_dir / "archive_jpg"
        self.archive_pdf_dir = settings.data_dir / "archive_pdf"
        self.exports_dir = settings.data_dir / "exports"
        self.run_log_path = settings.data_dir / "logs" / "ocr_runs.jsonl"
        self.tmp_doc_dir = settings.data_dir / "_tmp_doc"

    def _load_default_profile(self) -> ExportProfile:
        profile_path = self.settings.export_profiles_dir / self.settings.default_export_profile
        return load_export_profile(profile_path)

    def _load_profile_by_id(self, profile_id: str) -> ExportProfile:
        profiles = list_export_profiles(self.settings.export_profiles_dir)
        for profile in profiles:
            if profile.profile_id == profile_id:
                return profile
        raise KeyError(
            f"Export profile {profile_id!r} was not found in {self.settings.export_profiles_dir}."
        )

    def _serialize_warnings(self) -> list[dict[str, Any]]:
        return [
            {
                "source_file": warning.source_file.name,
                "line_number": warning.line_number,
                "scope": warning.scope,
                "text": warning.text,
                "code": warning.code,
                "message": warning.message,
            }
            for warning in self.masters.list_warnings()
        ]

    def get_lm_studio_status(self) -> dict[str, Any]:
        try:
            model = self.lm_client.detect_model()
        except LmStudioError as exc:
            return {
                "connected": False,
                "model_id": "",
                "quantization": "",
                "error": str(exc),
            }
        return {
            "connected": True,
            "model_id": model.model_id,
            "quantization": model.quantization,
            "error": "",
        }

    def list_inbox_files(self) -> list[dict[str, Any]]:
        if not self.inbox_dir.is_dir():
            return []
        items: list[dict[str, Any]] = []
        for path in sorted(self.inbox_dir.iterdir()):
            if not path.is_file() or path.suffix.lower() not in ALLOWED_IMAGE_EXTENSIONS:
                continue
            items.append(
                {
                    "filename": path.name,
                    "size_bytes": path.stat().st_size,
                }
            )
        return items

    def get_status(self) -> dict[str, Any]:
        all_receipts = self.receipts.list_receipts()
        pending = sum(1 for item in all_receipts if item.status == ReviewStatus.PENDING_REVIEW)
        approved = sum(1 for item in all_receipts if item.status == ReviewStatus.HUMAN_APPROVED)
        exported = sum(1 for item in all_receipts if item.status == ReviewStatus.EXPORTED)
        return {
            "data_dir": str(self.settings.data_dir),
            "data_dir_source": self.settings.data_dir_source,
            "coa_file": self.settings.coa_file_path.name,
            "store_alias_file": self.settings.store_alias_file_path.name,
            "account_count": len(self.masters.list_accounts()),
            "subaccount_count": len(self.masters.list_subaccounts()),
            "store_count": len(self.masters.list_stores()),
            "warnings": self._serialize_warnings(),
            "inbox_count": len(self.list_inbox_files()),
            "pending_count": pending,
            "approved_count": approved,
            "exported_count": exported,
            "default_export_profile": self.settings.default_export_profile,
            "lm_studio": self.get_lm_studio_status(),
        }

    def save_inbox_upload(self, filename: str, content: bytes) -> dict[str, Any]:
        if not content:
            raise ValueError("Uploaded file is empty.")
        clean_name = _validate_image_filename(filename)
        destination = _build_unique_inbox_path(self.inbox_dir, clean_name)
        destination.write_bytes(content)

        sha256 = compute_sha256(destination)
        if self.receipts.exists_by_sha256(sha256):
            destination.unlink(missing_ok=True)
            raise FileExistsError(
                f"Duplicate image rejected: {clean_name!r} (SHA-256 {sha256[:12]}...) "
                "was already imported."
            )
        return {
            "filename": destination.name,
            "sha256": sha256,
            "size_bytes": len(content),
        }

    def run_inbox_ocr(self) -> dict[str, Any]:
        if not self.inbox_dir.is_dir():
            return {"processed": 0, "skipped_duplicates": 0, "errors": []}

        image_paths = [
            path
            for path in sorted(self.inbox_dir.iterdir())
            if path.is_file() and path.suffix.lower() in ALLOWED_IMAGE_EXTENSIONS
        ]
        if not image_paths:
            return {"processed": 0, "skipped_duplicates": 0, "errors": []}

        profile = self._load_default_profile()
        active_model = self.lm_client.detect_model()
        stores = self.masters.list_stores()

        processed = 0
        skipped_duplicates = 0
        errors: list[str] = []

        for image_path in image_paths:
            sha256 = compute_sha256(image_path)
            if self.receipts.exists_by_sha256(sha256):
                skipped_duplicates += 1
                continue

            try:
                outcome = self.lm_client.extract_receipt(
                    image_path=image_path,
                    max_tax_rate_percent=profile.max_tax_rate_percent,
                    model_info=active_model,
                )
            except LmStudioError as exc:
                errors.append(f"{image_path.name}: {exc}")
                continue

            match = match_store_from_transcript(outcome.result.raw_transcript, stores)
            matched_store_id = match.store_id if match is not None else ""
            matched_by = match.matched_by if match is not None else "none"
            date_iso = (
                outcome.result.receipt_date.isoformat()
                if outcome.result.receipt_date is not None
                else ""
            )

            self.receipts.insert_receipt(
                StoredReceipt(
                    receipt_id=None,
                    sha256=outcome.result.sha256,
                    source_filename=image_path.name,
                    receipt_date_iso=date_iso,
                    store_name_raw=outcome.result.store_name_raw,
                    matched_store_id=matched_store_id,
                    total_amount=outcome.result.total_amount,
                    tax_total=outcome.result.tax_total,
                    raw_transcript=outcome.result.raw_transcript,
                    status=ReviewStatus.PENDING_REVIEW,
                    invoice_number=outcome.result.invoice_number,
                    source_image_path=str(image_path.resolve()),
                )
            )
            append_run_log(
                self.run_log_path,
                OcrRunLogEntry(
                    timestamp=make_utc_timestamp(),
                    model=outcome.model_id,
                    quantization=outcome.quantization,
                    latency_ms=outcome.latency_ms,
                    json_valid=outcome.json_valid,
                    tax_check_passed=outcome.tax_check_passed,
                    store_matched_by=matched_by,
                ),
            )
            processed += 1

        return {
            "processed": processed,
            "skipped_duplicates": skipped_duplicates,
            "errors": errors,
        }

    def list_receipts_payload(self, status: ReviewStatus | None = None) -> list[dict[str, Any]]:
        return [_serialize_receipt(item) for item in self.receipts.list_receipts(status=status)]

    def get_receipt_payload(self, receipt_id: int) -> dict[str, Any] | None:
        item = self.receipts.get_receipt(receipt_id)
        if item is None:
            return None
        return _serialize_receipt(item)

    def get_receipt_image_path(self, receipt_id: int) -> Path | None:
        item = self.receipts.get_receipt(receipt_id)
        if item is None:
            return None
        for candidate in (item.archived_jpg_path, item.source_image_path):
            if candidate and Path(candidate).is_file():
                return Path(candidate)
        return None

    def approve_and_archive_receipt(
        self,
        receipt_id: int,
        update: ReceiptReviewUpdate,
    ) -> dict[str, Any]:
        existing = self.receipts.get_receipt(receipt_id)
        if existing is None:
            raise KeyError(f"Receipt #{receipt_id} was not found.")

        self.receipts.update_receipt_review(receipt_id, update)
        source_path = self.get_receipt_image_path(receipt_id)
        if source_path is None:
            raise FileNotFoundError(
                f"Cannot archive receipt #{receipt_id}: source image file is missing."
            )

        date_compact = update.receipt_date_iso.replace("-", "") or "00000000"
        metadata = ReceiptArchiveMetadata(
            receipt_date_yyyymmdd=date_compact,
            total_amount=update.total_amount,
            store_key=update.matched_store_id or existing.store_name_raw or "UnknownStore",
            book_label=update.book_label,
            raw_transcript=existing.raw_transcript,
            journal_summary_lines=_build_journal_summary_lines(update),
            invoice_number=update.invoice_number,
            tax_total=update.tax_total,
            sha256=existing.sha256,
        )

        # Only move original to _done/ when it is still sitting inside inbox/.
        should_move_done = (
            bool(existing.source_image_path)
            and Path(existing.source_image_path).is_file()
            and Path(existing.source_image_path).resolve().parent == self.inbox_dir.resolve()
        )
        archived = archive_receipt(
            source_image_path=source_path,
            jpg_archive_dir=self.archive_jpg_dir,
            pdf_archive_dir=self.archive_pdf_dir,
            metadata=metadata,
            done_dir=self.done_dir if should_move_done else None,
        )
        final_record = self.receipts.mark_archived(
            receipt_id=receipt_id,
            archived_jpg_path=str(archived.jpg_path),
            archived_pdf_path=str(archived.pdf_path),
            status=ReviewStatus.HUMAN_APPROVED,
        )
        return _serialize_receipt(final_record)

    def list_masters_payload(self) -> dict[str, Any]:
        return {
            "coa_file": self.settings.coa_file_path.name,
            "store_alias_file": self.settings.store_alias_file_path.name,
            "accounts": [asdict(entry) for entry in self.masters.list_accounts()],
            "subaccounts": [
                {
                    "parent_account_code": entry.parent_account_code,
                    "parent_account_name": entry.parent_account_name,
                    "code": entry.code,
                    "name": entry.name,
                }
                for entry in self.masters.list_subaccounts()
            ],
            "stores": [
                {
                    "store_id": store.store_id,
                    "canonical_name": store.canonical_name,
                    "aliases": list(store.aliases),
                    "invoice_number": store.invoice_number,
                    "phone_number": store.phone_number,
                    "default_patterns": list(store.default_patterns),
                    "is_special": store.is_special,
                }
                for store in self.masters.list_stores()
            ],
            "warnings": self._serialize_warnings(),
        }

    def reload_masters(self) -> dict[str, Any]:
        self.masters.reload()
        return self.list_masters_payload()

    def add_store_alias(self, store_id: str, raw_alias: str) -> dict[str, Any]:
        added = self.masters.add_store_alias(store_id, raw_alias)
        return {
            "store_id": store_id,
            "added_alias": added,
            "warnings": self._serialize_warnings(),
        }

    def list_export_profiles_payload(self) -> list[dict[str, Any]]:
        profiles = list_export_profiles(self.settings.export_profiles_dir)
        return [profile.model_dump() for profile in profiles]

    def export_csv(
        self,
        profile_id: str,
        receipt_ids: list[int] | None = None,
        mark_exported: bool = False,
    ) -> tuple[str, bytes, str]:
        profile = self._load_profile_by_id(profile_id)
        all_receipts = self.receipts.list_receipts()

        if receipt_ids:
            id_set = set(receipt_ids)
            selected = [item for item in all_receipts if item.receipt_id in id_set]
        else:
            selected = [
                item
                for item in all_receipts
                if item.status in {ReviewStatus.HUMAN_APPROVED, ReviewStatus.EXPORTED}
            ]

        rows: list[JournalExportRow] = []
        for item in selected:
            description = " ".join(
                part
                for part in (item.matched_store_id or item.store_name_raw, item.memo)
                if part
            )
            rows.append(
                JournalExportRow(
                    receipt_date_iso=item.receipt_date_iso,
                    debit_code=item.debit_account_code,
                    debit_name=item.debit_account_name,
                    credit_code=item.credit_account_code,
                    credit_name=item.credit_account_name,
                    amount=item.total_amount,
                    tax_amount=item.tax_total,
                    description=description,
                    memo=item.memo,
                    invoice_number=item.invoice_number,
                )
            )

        csv_bytes = export_rows_to_csv_bytes(rows, profile)
        if mark_exported:
            ids_to_mark = [
                item.receipt_id for item in selected if item.receipt_id is not None
            ]
            self.receipts.mark_exported(ids_to_mark)

        filename = f"receipts_{profile.profile_id}.csv"
        media_type = f"text/csv; charset={profile.encoding}"
        return filename, csv_bytes, media_type

    def run_document_ocr(self, filename: str, content: bytes) -> dict[str, Any]:
        if not content:
            raise ValueError("Uploaded document image is empty.")
        clean_name = _validate_image_filename(filename)
        self.tmp_doc_dir.mkdir(parents=True, exist_ok=True)
        temp_path = self.tmp_doc_dir / clean_name
        temp_path.write_bytes(content)
        try:
            result = self.lm_client.extract_document(temp_path)
        finally:
            temp_path.unlink(missing_ok=True)

        return {
            "source_filename": clean_name,
            "sha256": result.sha256,
            "raw_ocr_text": result.raw_ocr_text,
            "transcript": result.transcript,
        }
