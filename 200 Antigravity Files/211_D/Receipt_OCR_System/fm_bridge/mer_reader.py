"""UTF-8 Merge (.mer) reader for FileMaker 17 Runtime exports from 仕訳パターン明細."""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path

ROUTING_COLUMNS = frozenset(
    {
        "店舗ID",
        "店舗名",
        "検索キーワード",
        "パターンID",
        "パターン名称",
        "標準フラグ",
        "使用フラグ",
        "行番号",
        "行有効フラグ",
    }
)

AMOUNT_RULE_COLUMNS = frozenset(
    {
        "借方金額ルール",
        "借方消費税額ルール",
        "貸方金額ルール",
        "貸方消費税額ルール",
    }
)


@dataclass(frozen=True)
class FmPatternRow:
    """One journal line exported from FileMaker 17 Runtime (仕訳パターン明細)."""

    store_id: str
    store_name: str
    search_keywords: str
    pattern_id: str
    pattern_name: str
    is_default: bool
    is_pattern_active: bool
    line_number: int
    is_line_active: bool
    debit_amount_rule: str
    debit_tax_rule: str
    credit_amount_rule: str
    credit_tax_rule: str
    static_accounting_fields: dict[str, str] = field(default_factory=dict)


def strip_table_prefix(header_name: str) -> str:
    """Strip FileMaker related-table prefixes (e.g. '店舗マスター::店舗名' -> '店舗名')."""
    cleaned = header_name.strip().lstrip("\ufeff")
    if "::" not in cleaned:
        return cleaned
    return cleaned.split("::", maxsplit=1)[1].strip()


def _parse_flag(raw_value: str) -> bool:
    return raw_value.strip().lower() in {"1", "true", "yes", "on", "有効", "標準"}


def _parse_int(raw_value: str, field_name: str, row_index: int, mer_path: Path) -> int:
    text = raw_value.strip()
    if not text:
        return 0
    try:
        return int(text)
    except ValueError as exc:
        raise ValueError(
            f"Invalid integer {raw_value!r} for {field_name!r} on row {row_index} of {mer_path}."
        ) from exc


def read_pattern_mer_file(mer_path: Path) -> list[FmPatternRow]:
    """Read a UTF-8 FileMaker .mer export into typed FmPatternRow records."""
    if not mer_path.exists():
        raise FileNotFoundError(
            f"Failed to read FileMaker .mer export: file does not exist at {mer_path}"
        )

    rows: list[FmPatternRow] = []
    with mer_path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        raw_headers = next(reader, None)
        if not raw_headers:
            raise ValueError(f"Failed to read FileMaker .mer export: {mer_path} is empty.")

        headers = [strip_table_prefix(column) for column in raw_headers]
        missing = sorted(ROUTING_COLUMNS - set(headers))
        if missing:
            raise ValueError(
                f"Failed to parse {mer_path}: missing required routing columns {missing}."
            )

        for row_index, raw_values in enumerate(reader, start=2):
            if not any(cell.strip() for cell in raw_values):
                continue

            record = {
                header: (raw_values[idx].strip() if idx < len(raw_values) else "")
                for idx, header in enumerate(headers)
            }
            static_fields = {
                key: value
                for key, value in record.items()
                if key not in ROUTING_COLUMNS and key not in AMOUNT_RULE_COLUMNS
            }

            rows.append(
                FmPatternRow(
                    store_id=record["店舗ID"],
                    store_name=record["店舗名"],
                    search_keywords=record["検索キーワード"],
                    pattern_id=record["パターンID"],
                    pattern_name=record["パターン名称"],
                    is_default=_parse_flag(record["標準フラグ"]),
                    is_pattern_active=_parse_flag(record["使用フラグ"]),
                    line_number=_parse_int(record["行番号"], "行番号", row_index, mer_path),
                    is_line_active=_parse_flag(record["行有効フラグ"]),
                    debit_amount_rule=record.get("借方金額ルール", ""),
                    debit_tax_rule=record.get("借方消費税額ルール", ""),
                    credit_amount_rule=record.get("貸方金額ルール", ""),
                    credit_tax_rule=record.get("貸方消費税額ルール", ""),
                    static_accounting_fields=static_fields,
                )
            )

    return rows
