"""Receipt archival: Windows/FM17-safe filenames, EXIF JPG, 2-page PDF, and _done move."""

from __future__ import annotations

import re
import shutil
from dataclasses import dataclass
from pathlib import Path

from PIL import Image
from reportlab.lib.pagesizes import A4
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen import canvas

from core.ocr.image_prep import DEFAULT_MAX_LONG_EDGE, prepare_image_for_vlm

# Keep full paths comfortably below Windows / FileMaker 17's 260-char MAX_PATH limit.
MAX_FULL_PATH_LENGTH = 240
MAX_FILENAME_STEM_LENGTH = 100
EXIF_TAG_XP_SUBJECT = 0x9C9F
JAPANESE_PDF_FONT_NAME = "HeiseiKakuGo-W5"

_ILLEGAL_CHARS_RE = re.compile(r'[\\/:*?"<>|\x00-\x1f]')
_RESERVED_WINDOWS_NAMES = {
    "CON",
    "PRN",
    "AUX",
    "NUL",
    *(f"COM{i}" for i in range(1, 10)),
    *(f"LPT{i}" for i in range(1, 10)),
}


@dataclass(frozen=True)
class ReceiptArchiveMetadata:
    """Neutral archive metadata embedded in EXIF XPSubject and PDF Page 2."""

    receipt_date_yyyymmdd: str
    total_amount: int
    store_key: str
    book_label: str = ""
    raw_transcript: str = ""
    journal_summary_lines: tuple[str, ...] = ()
    invoice_number: str = ""
    tax_total: int = 0
    sha256: str = ""


@dataclass(frozen=True)
class ArchivedReceiptPaths:
    """Paths produced when archiving one receipt."""

    jpg_path: Path
    pdf_path: Path
    done_source_path: Path | None = None


def sanitize_filename_segment(text: str) -> str:
    """Strip Windows-illegal chars, collapse spaces, and guard reserved device names."""
    replaced = _ILLEGAL_CHARS_RE.sub("", text.replace("\u3000", " "))
    collapsed = " ".join(replaced.strip().split())
    cleaned = collapsed.strip(". ")
    if not cleaned:
        return ""
    if cleaned.upper() in _RESERVED_WINDOWS_NAMES:
        return f"{cleaned}_"
    return cleaned


def _normalize_extension(extension: str) -> str:
    trimmed = extension.strip()
    if not trimmed:
        return ""
    return trimmed if trimmed.startswith(".") else f".{trimmed}"


def sanitize_and_cap_filename(
    target_dir: Path,
    prefix: str,
    trimmable_middle: str,
    suffix: str,
    extension: str,
    max_stem_length: int = MAX_FILENAME_STEM_LENGTH,
    max_full_path_length: int = MAX_FULL_PATH_LENGTH,
) -> Path:
    """Build a safe path capping only trimmable_middle to stay under Windows/FM17 limits."""
    resolved_dir = target_dir.resolve()
    ext = _normalize_extension(extension)
    clean_prefix = sanitize_filename_segment(prefix)
    clean_middle = sanitize_filename_segment(trimmable_middle)
    clean_suffix = sanitize_filename_segment(suffix)

    available_by_path = max_full_path_length - len(str(resolved_dir)) - 1 - len(ext)
    available_stem = min(max_stem_length, available_by_path)
    fixed_len = len(clean_prefix) + len(clean_suffix)
    if available_stem < fixed_len + 1:
        raise ValueError(
            f"Cannot build safe filename in {resolved_dir}: directory path leaves only "
            f"{available_stem} stem chars, but fixed parts require at least {fixed_len + 1}."
        )

    max_middle_len = available_stem - fixed_len
    trimmed_middle = clean_middle[:max_middle_len].rstrip(". _")
    stem = f"{clean_prefix}{trimmed_middle}{clean_suffix}".strip(". ")
    return resolved_dir / f"{stem}{ext}"


def build_receipt_filename(
    target_dir: Path,
    metadata: ReceiptArchiveMetadata,
    extension: str,
    max_stem_length: int = MAX_FILENAME_STEM_LENGTH,
    max_full_path_length: int = MAX_FULL_PATH_LENGTH,
) -> Path:
    """Build short Date + Amount + Store + Book filename (no Dr/Cr accounts at end)."""
    clean_date = sanitize_filename_segment(metadata.receipt_date_yyyymmdd) or "00000000"
    amount_digits = max(0, int(metadata.total_amount))
    prefix = f"{clean_date}_RCPT_{amount_digits:08d}_"
    return sanitize_and_cap_filename(
        target_dir=target_dir,
        prefix=prefix,
        trimmable_middle=metadata.store_key or "UnknownStore",
        suffix=metadata.book_label,
        extension=extension,
        max_stem_length=max_stem_length,
        max_full_path_length=max_full_path_length,
    )


def format_exif_subject_block(metadata: ReceiptArchiveMetadata) -> str:
    """Format a human-readable UTF-8 metadata block for EXIF XPSubject and PDF Page 2."""
    lines = [
        f"Date: {metadata.receipt_date_yyyymmdd}",
        f"Store: {metadata.store_key}",
        f"Total: ¥{metadata.total_amount:,}",
        f"Tax: ¥{metadata.tax_total:,}",
    ]
    if metadata.book_label:
        lines.append(f"Book: {metadata.book_label}")
    if metadata.invoice_number:
        lines.append(f"Invoice: {metadata.invoice_number}")
    if metadata.sha256:
        lines.append(f"SHA-256: {metadata.sha256}")
    if metadata.journal_summary_lines:
        lines.append("")
        lines.append("[Journal Lines]")
        lines.extend(metadata.journal_summary_lines)
    if metadata.raw_transcript:
        lines.append("")
        lines.append("[OCR Transcript]")
        lines.append(metadata.raw_transcript)
    return "\n".join(lines)


def save_exif_archived_jpg(
    source_image_path: Path,
    destination_jpg_path: Path,
    metadata: ReceiptArchiveMetadata,
    max_long_edge: int = DEFAULT_MAX_LONG_EDGE,
    jpeg_quality: int = 88,
) -> Path:
    """Save EXIF-oriented JPEG embedding receipt metadata in Windows XPSubject (0x9C9F)."""
    prepared = prepare_image_for_vlm(source_image_path, max_long_edge=max_long_edge)
    subject_text = format_exif_subject_block(metadata)
    exif = Image.Exif()
    exif[EXIF_TAG_XP_SUBJECT] = subject_text.encode("utf-16le") + b"\x00\x00"

    destination_jpg_path.parent.mkdir(parents=True, exist_ok=True)
    prepared.save(
        destination_jpg_path,
        format="JPEG",
        quality=jpeg_quality,
        exif=exif.tobytes(),
    )
    return destination_jpg_path


def read_exif_subject(jpg_path: Path) -> str:
    """Read and decode Windows XPSubject (0x9C9F) from an archived JPEG."""
    if not jpg_path.is_file():
        raise FileNotFoundError(f"Cannot read EXIF subject: file does not exist at {jpg_path}")

    with Image.open(jpg_path) as opened:
        raw_value = opened.getexif().get(EXIF_TAG_XP_SUBJECT)

    if raw_value is None:
        return ""
    if isinstance(raw_value, bytes):
        return raw_value.decode("utf-16le", errors="replace").rstrip("\x00")
    return str(raw_value)


def _ensure_japanese_pdf_font() -> str:
    if JAPANESE_PDF_FONT_NAME not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(UnicodeCIDFont(JAPANESE_PDF_FONT_NAME))
    return JAPANESE_PDF_FONT_NAME


def _wrap_text_to_width(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    wrapped: list[str] = []
    for paragraph in text.splitlines():
        if not paragraph:
            wrapped.append("")
            continue
        current = ""
        for char in paragraph:
            candidate = current + char
            if pdfmetrics.stringWidth(candidate, font_name, font_size) <= max_width:
                current = candidate
            else:
                if current:
                    wrapped.append(current)
                current = char
        if current:
            wrapped.append(current)
    return wrapped


def save_two_page_receipt_pdf(
    source_image_path: Path,
    destination_pdf_path: Path,
    metadata: ReceiptArchiveMetadata,
    max_long_edge: int = DEFAULT_MAX_LONG_EDGE,
) -> Path:
    """Save exactly 2 A4 pages: receipt image on Page 1, selectable Japanese text on Page 2."""
    font_name = _ensure_japanese_pdf_font()
    prepared = prepare_image_for_vlm(source_image_path, max_long_edge=max_long_edge)
    page_width, page_height = A4
    margin = 36.0
    max_box_w = page_width - (margin * 2)
    max_box_h = page_height - (margin * 2)

    destination_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(str(destination_pdf_path), pagesize=A4)

    # Page 1: receipt image fitted within A4 margins preserving aspect ratio.
    img_w, img_h = prepared.size
    scale = min(max_box_w / max(1, img_w), max_box_h / max(1, img_h))
    draw_w = img_w * scale
    draw_h = img_h * scale
    draw_x = (page_width - draw_w) / 2
    draw_y = (page_height - draw_h) / 2
    pdf.drawImage(ImageReader(prepared), draw_x, draw_y, width=draw_w, height=draw_h)
    pdf.showPage()

    # Page 2: structured receipt metadata + journal summary + OCR transcript.
    text_block = format_exif_subject_block(metadata)
    font_size = 9.5
    leading = 13.5
    pdf.setFont(font_name, 12)
    pdf.drawString(margin, page_height - margin, "Receipt Data & OCR Transcript")

    y_pos = page_height - margin - 24.0
    pdf.setFont(font_name, font_size)
    wrapped_lines = _wrap_text_to_width(text_block, font_name, font_size, max_box_w)
    for line in wrapped_lines:
        if y_pos < margin:
            break
        pdf.drawString(margin, y_pos, line)
        y_pos -= leading

    pdf.showPage()
    pdf.save()
    return destination_pdf_path


def _resolve_unique_path(
    target_dir: Path,
    metadata: ReceiptArchiveMetadata,
    extension: str,
    max_stem_length: int = MAX_FILENAME_STEM_LENGTH,
    max_full_path_length: int = MAX_FULL_PATH_LENGTH,
) -> Path:
    base_path = build_receipt_filename(
        target_dir,
        metadata,
        extension,
        max_stem_length=max_stem_length,
        max_full_path_length=max_full_path_length,
    )
    if not base_path.exists():
        return base_path

    clean_date = sanitize_filename_segment(metadata.receipt_date_yyyymmdd) or "00000000"
    amount_digits = max(0, int(metadata.total_amount))
    prefix = f"{clean_date}_RCPT_{amount_digits:08d}_"
    for counter in range(2, 1000):
        candidate = sanitize_and_cap_filename(
            target_dir=target_dir,
            prefix=prefix,
            trimmable_middle=metadata.store_key or "UnknownStore",
            suffix=f"{metadata.book_label}_{counter:02d}",
            extension=extension,
            max_stem_length=max_stem_length,
            max_full_path_length=max_full_path_length,
        )
        if not candidate.exists():
            return candidate

    raise FileExistsError(f"Could not find a unique archive filename in {target_dir}.")


def move_original_to_done(source_path: Path, done_dir: Path) -> Path:
    """Move processed source image into _done/ using a collision-safe filename."""
    if not source_path.is_file():
        raise FileNotFoundError(f"Cannot move source image to _done: {source_path} not found.")

    done_dir.mkdir(parents=True, exist_ok=True)
    destination = done_dir / source_path.name
    if destination.exists():
        for counter in range(2, 1000):
            candidate = done_dir / f"{source_path.stem}_{counter:02d}{source_path.suffix}"
            if not candidate.exists():
                destination = candidate
                break
        else:
            raise FileExistsError(
                f"Could not find a unique _done filename for {source_path.name} in {done_dir}."
            )

    shutil.move(str(source_path), str(destination))
    return destination


def archive_receipt(
    source_image_path: Path,
    jpg_archive_dir: Path,
    pdf_archive_dir: Path,
    metadata: ReceiptArchiveMetadata,
    done_dir: Path | None = None,
) -> ArchivedReceiptPaths:
    """Archive one receipt as EXIF .jpg + 2-page PDF and optionally move original to _done/."""
    jpg_path = _resolve_unique_path(jpg_archive_dir, metadata, ".jpg")
    pdf_path = _resolve_unique_path(pdf_archive_dir, metadata, ".pdf")

    save_exif_archived_jpg(source_image_path, jpg_path, metadata)
    save_two_page_receipt_pdf(source_image_path, pdf_path, metadata)

    done_source_path: Path | None = None
    if done_dir is not None:
        done_source_path = move_original_to_done(source_image_path, done_dir)

    return ArchivedReceiptPaths(
        jpg_path=jpg_path,
        pdf_path=pdf_path,
        done_source_path=done_source_path,
    )
