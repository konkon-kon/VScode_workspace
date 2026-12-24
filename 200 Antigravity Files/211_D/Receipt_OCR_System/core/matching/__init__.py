"""Store matching (invoice -> phone -> alias) and journal amount_rule resolution."""

from core.matching.amount_rules import (
    AmountRuleError,
    ReceiptAmounts,
    resolve_amount_rule,
    should_skip_journal_line,
)
from core.matching.models import JournalLineRule, StoreMatch
from core.matching.store_matcher import (
    extract_invoice_numbers,
    extract_phone_numbers,
    match_store_from_transcript,
)

__all__ = [
    "AmountRuleError",
    "JournalLineRule",
    "ReceiptAmounts",
    "StoreMatch",
    "extract_invoice_numbers",
    "extract_phone_numbers",
    "match_store_from_transcript",
    "resolve_amount_rule",
    "should_skip_journal_line",
]
