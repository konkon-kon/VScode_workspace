"""Colocated tests for fm_bridge (FileMaker 17 Runtime UTF-8 .mer & error.txt)."""

from pathlib import Path

from fm_bridge import (
    clear_error_file,
    read_pattern_mer_file,
    strip_table_prefix,
    write_error_file,
)


def test_strip_table_prefix_removes_filemaker_table_qualifier() -> None:
    assert strip_table_prefix("店舗マスター::店舗名") == "店舗名"
    assert strip_table_prefix("\ufeff仕訳パターン明細::行番号") == "行番号"
    assert strip_table_prefix("借方金額ルール") == "借方金額ルール"


def test_read_pattern_mer_file_parses_routing_and_amount_rule_slots(tmp_path: Path) -> None:
    mer_file = tmp_path / "patterns.mer"
    mer_file.write_text(
        (
            "店舗マスター::店舗ID,店舗マスター::店舗名,店舗マスター::検索キーワード,"
            "仕訳パターンマスター::パターンID,仕訳パターンマスター::パターン名称,"
            "仕訳パターンマスター::標準フラグ,仕訳パターンマスター::使用フラグ,"
            "行番号,行有効フラグ,借方勘定科目コード,借方金額ルール,借方消費税額ルール,"
            "貸方金額ルール,貸方消費税額ルール\r\n"
            "ST001,バロー,Valor;バロー,P001,通常購入,1,1,1,1,2470,TAXABLE_10_NET,TAX_10,TOTAL,ZERO\r\n"
        ),
        encoding="utf-8-sig",
    )

    rows = read_pattern_mer_file(mer_file)

    assert len(rows) == 1
    row = rows[0]
    assert row.store_id == "ST001"
    assert row.store_name == "バロー"
    assert row.is_default is True
    assert row.line_number == 1
    assert row.debit_amount_rule == "TAXABLE_10_NET"
    assert row.credit_tax_rule == "ZERO"
    assert row.static_accounting_fields["借方勘定科目コード"] == "2470"


def test_error_file_write_and_clear_for_filemaker_17(tmp_path: Path) -> None:
    error_path = write_error_file(tmp_path, "Failed to parse patterns.mer: missing column")
    assert error_path.exists()
    assert "missing column" in error_path.read_text(encoding="utf-8")

    clear_error_file(tmp_path)
    assert not error_path.exists()
