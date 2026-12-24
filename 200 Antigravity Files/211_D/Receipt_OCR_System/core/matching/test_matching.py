"""Colocated tests for core.matching."""

import pytest

from core.masters import StoreEntry
from core.matching import (
    AmountRuleError,
    ReceiptAmounts,
    match_store_from_transcript,
    resolve_amount_rule,
    should_skip_journal_line,
)


def test_store_matcher_prefers_invoice_and_phone_before_alias() -> None:
    stores = [
        StoreEntry(
            store_id="ST001",
            canonical_name="バロー",
            aliases=("Valer®",),
            invoice_number="T1234567890123",
            phone_number="077-555-1234",
        ),
    ]

    by_invoice = match_store_from_transcript("領収書 登録番号 T1234567890123", stores)
    assert by_invoice is not None
    assert by_invoice.matched_by == "invoice_number"

    by_phone = match_store_from_transcript("TEL 077-555-1234 合計 1100", stores)
    assert by_phone is not None
    assert by_phone.matched_by == "phone_number"

    by_alias = match_store_from_transcript("Valer® 守山店 合計 1100", stores)
    assert by_alias is not None
    assert by_alias.matched_by == "alias"


def test_amount_rules_resolve_all_tokens_and_auto_skip_zero_lines() -> None:
    amounts = ReceiptAmounts(
        total=1180,
        tax_total=100,
        non_taxable=0,
        taxable_gross_by_rate={10: 1100, 8: 80},
        tax_by_rate={10: 100, 8: 0},
    )

    assert resolve_amount_rule("TOTAL", amounts) == 1180
    assert resolve_amount_rule("SUBTOTAL_EXCL_TAX", amounts) == 1080
    assert resolve_amount_rule("TAX_TOTAL", amounts) == 100
    assert resolve_amount_rule("TAXABLE_10_GROSS", amounts) == 1100
    assert resolve_amount_rule("TAXABLE_10_NET", amounts) == 1000
    assert resolve_amount_rule("TAX_10", amounts) == 100
    assert resolve_amount_rule("TAXABLE_8_GROSS", amounts) == 80
    assert resolve_amount_rule("ZERO", amounts) == 0

    assert should_skip_journal_line("NON_TAXABLE", "ZERO", amounts) is True
    assert should_skip_journal_line("TAXABLE_10_NET", "TOTAL", amounts) is False

    with pytest.raises(AmountRuleError, match="Unknown amount_rule token"):
        resolve_amount_rule("MYSTERY_RULE", amounts)
