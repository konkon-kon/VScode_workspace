"""Deterministic amount_rule token resolver and 0/0 auto-skip rule."""

from __future__ import annotations

from dataclasses import dataclass, field


class AmountRuleError(ValueError):
    """Raised when a pattern contains an unknown amount_rule token."""


@dataclass(frozen=True)
class ReceiptAmounts:
    """Neutral monetary facts extracted from a receipt (no tax math hardcoded)."""

    total: int
    tax_total: int = 0
    non_taxable: int = 0
    # Keyed by integer tax rate percent (e.g. 10, 8) supplied from receipt OCR/review
    taxable_gross_by_rate: dict[int, int] = field(default_factory=dict)
    tax_by_rate: dict[int, int] = field(default_factory=dict)

    @property
    def subtotal_excl_tax(self) -> int:
        return max(0, self.total - self.tax_total)

    def gross_for_rate(self, rate_percent: int) -> int:
        return self.taxable_gross_by_rate.get(rate_percent, 0)

    def tax_for_rate(self, rate_percent: int) -> int:
        return self.tax_by_rate.get(rate_percent, 0)

    def net_for_rate(self, rate_percent: int) -> int:
        gross = self.gross_for_rate(rate_percent)
        tax = self.tax_for_rate(rate_percent)
        return max(0, gross - tax)


def _parse_rate_token(token: str) -> tuple[str, int] | None:
    """Parse dynamic rate tokens like TAXABLE_10_NET, TAXABLE_8_GROSS, or TAX_10."""
    parts = token.split("_")
    if len(parts) == 2 and parts[0] == "TAX" and parts[1].isdigit():
        return ("TAX", int(parts[1]))

    if (
        len(parts) == 3
        and parts[0] == "TAXABLE"
        and parts[1].isdigit()
        and parts[2] in {"NET", "GROSS"}
    ):
        return (f"TAXABLE_{parts[2]}", int(parts[1]))

    return None


def resolve_amount_rule(rule_token: str, amounts: ReceiptAmounts) -> int:
    """Resolve a FileMaker/pattern amount_rule token into an integer yen amount."""
    normalized = rule_token.strip().upper()
    if not normalized or normalized == "ZERO":
        return 0
    if normalized == "TOTAL":
        return amounts.total
    if normalized == "SUBTOTAL_EXCL_TAX":
        return amounts.subtotal_excl_tax
    if normalized == "TAX_TOTAL":
        return amounts.tax_total
    if normalized == "NON_TAXABLE":
        return amounts.non_taxable

    rate_match = _parse_rate_token(normalized)
    if rate_match is not None:
        kind, rate_percent = rate_match
        if kind == "TAX":
            return amounts.tax_for_rate(rate_percent)
        if kind == "TAXABLE_GROSS":
            return amounts.gross_for_rate(rate_percent)
        if kind == "TAXABLE_NET":
            return amounts.net_for_rate(rate_percent)

    raise AmountRuleError(
        f"Unknown amount_rule token {rule_token!r}. "
        "Expected TOTAL, SUBTOTAL_EXCL_TAX, TAX_TOTAL, NON_TAXABLE, ZERO, "
        "TAX_<rate>, TAXABLE_<rate>_NET, or TAXABLE_<rate>_GROSS."
    )


def should_skip_journal_line(
    debit_amount_rule: str,
    credit_amount_rule: str,
    amounts: ReceiptAmounts,
) -> bool:
    """Return True when both debit and credit amounts resolve to 0 (Auto-Skip Rule)."""
    debit_amount = resolve_amount_rule(debit_amount_rule, amounts)
    credit_amount = resolve_amount_rule(credit_amount_rule, amounts)
    return debit_amount == 0 and credit_amount == 0
