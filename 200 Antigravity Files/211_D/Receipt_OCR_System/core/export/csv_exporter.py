"""Profile-driven accounting CSV exporter (rules live strictly in export_profiles/*.json)."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from datetime import date

from core.export.models import ExportProfile


@dataclass(frozen=True)
class JournalExportRow:
    """Accounting-software-neutral single journal line ready for CSV export."""

    receipt_date_iso: str
    debit_code: str
    debit_name: str
    credit_code: str
    credit_name: str
    amount: int
    tax_amount: int = 0
    debit_sub_code: str = ""
    debit_sub_name: str = ""
    credit_sub_code: str = ""
    credit_sub_name: str = ""
    debit_tax_category: str = ""
    debit_tax_rate_label: str = ""
    credit_tax_category: str = ""
    description: str = ""
    memo: str = ""
    invoice_number: str = ""


def format_date_for_profile(iso_date: str, profile: ExportProfile) -> tuple[str, str]:
    """Format an ISO YYYY-MM-DD date string and weekday using ExportProfile settings."""
    if not iso_date.strip():
        return "", ""
    parsed = date.fromisoformat(iso_date.strip())
    weekday_label = (
        profile.weekdays_jp[parsed.weekday()] if parsed.weekday() < len(profile.weekdays_jp) else ""
    )

    if profile.date_format == "yyyy/ M/ d":
        month_part = f"{parsed.month:2d}"
        day_part = f"{parsed.day:2d}"
        return f"{parsed.year}/{month_part}/{day_part}", weekday_label

    return f"{parsed.year:04d}/{parsed.month:02d}/{parsed.day:02d}", weekday_label


def _build_field_values(
    row: JournalExportRow,
    sequence_number: int,
    formatted_date: str,
    weekday_label: str,
) -> dict[str, str]:
    amount_str = str(row.amount)
    tax_str = str(row.tax_amount) if row.tax_amount > 0 else "0"
    seq_str = str(sequence_number)
    return {
        # Wakuwaku / Ranran (43-column layout)
        "伝票連番": seq_str,
        "伝票日付": formatted_date,
        "曜日": weekday_label,
        "仕訳連番": "1",
        "借方勘定科目コード": row.debit_code,
        "借方勘定科目名称": row.debit_name,
        "借方補助科目コード": row.debit_sub_code,
        "借方補助科目名称": row.debit_sub_name,
        "借方金額": amount_str,
        "借方消費税額": tax_str,
        "借方税区分": row.debit_tax_category,
        "借方税率": row.debit_tax_rate_label,
        "貸方勘定科目コード": row.credit_code,
        "貸方勘定科目名称": row.credit_name,
        "貸方補助科目コード": row.credit_sub_code,
        "貸方補助科目名称": row.credit_sub_name,
        "貸方金額": amount_str,
        "貸方消費税額": "0",
        "貸方税区分": row.credit_tax_category,
        "摘要文": row.description,
        "メモ内容1": row.memo,
        # Yayoi & MoneyForward shared headers
        "伝票No.": seq_str,
        "取引No": seq_str,
        "取引日付": formatted_date,
        "取引日": formatted_date,
        "借方勘定科目": row.debit_name,
        "借方補助科目": row.debit_sub_name,
        "借方税額": tax_str,
        "借方税金額": tax_str,
        "借方金額(円)": amount_str,
        "借方インボイス": row.invoice_number,
        "貸方勘定科目": row.credit_name,
        "貸方補助科目": row.credit_sub_name,
        "貸方税額": "0",
        "貸方税金額": "0",
        "貸方金額(円)": amount_str,
        "摘要": row.description,
        "仕訳メモ": row.memo,
    }


def export_rows_to_csv_bytes(rows: list[JournalExportRow], profile: ExportProfile) -> bytes:
    """Serialize JournalExportRow items into encoded CSV bytes matching ExportProfile."""
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, delimiter=profile.delimiter, lineterminator=profile.newline)
    writer.writerow(profile.columns)

    for index, row in enumerate(rows, start=1):
        formatted_date, weekday_label = format_date_for_profile(row.receipt_date_iso, profile)
        mapped = dict(profile.defaults)
        mapped.update(_build_field_values(row, index, formatted_date, weekday_label))
        writer.writerow([mapped.get(column_name, "") for column_name in profile.columns])

    return buffer.getvalue().encode(profile.encoding, errors="replace")
