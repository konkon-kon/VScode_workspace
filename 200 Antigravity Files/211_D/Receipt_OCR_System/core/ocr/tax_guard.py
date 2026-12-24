"""Deterministic tax deduplication and sanity guardrail.

Tax rates are never hardcoded here; the caller passes the maximum active tax rate
from the loaded export profile so future rate changes require zero Python edits.
"""

from __future__ import annotations


def calculate_max_plausible_tax(total_amount: int, max_tax_rate_percent: int) -> int:
    """Return the upper bound for consumption tax included in total_amount.

    For a 10% max rate this evaluates to total * 10 // 110 + 1, allowing +1 yen
    for receipt rounding while catching double-counted tax lines.
    """
    if total_amount <= 0 or max_tax_rate_percent <= 0:
        return 0
    return (total_amount * max_tax_rate_percent) // (100 + max_tax_rate_percent) + 1


def deduplicate_and_guard_tax(
    tax_candidates: list[int],
    total_amount: int,
    max_tax_rate_percent: int,
) -> int:
    """Sum unique positive tax candidates while blocking double-counted totals."""
    positive_values = [value for value in tax_candidates if value > 0]
    if not positive_values:
        return 0

    max_allowed = calculate_max_plausible_tax(total_amount, max_tax_rate_percent)

    # First try summing distinct tax lines (fixes repeated summary lines like Fresco receipts).
    unique_sum = sum(dict.fromkeys(positive_values))
    if unique_sum <= max_allowed:
        return unique_sum

    # If the sum still exceeds the guardrail (e.g., total tax + breakdown both listed),
    # keep the largest single plausible tax amount.
    plausible_values = [value for value in positive_values if value <= max_allowed]
    if not plausible_values:
        return 0
    return max(plausible_values)
