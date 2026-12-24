"""Typed boundary models for store matching and journal pattern line rules."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class StoreMatch:
    """Result of matching a receipt transcript against StoreEntry masters."""

    store_id: str
    canonical_name: str
    matched_by: str  # "invoice_number", "phone_number", "canonical_name", or "alias"
    matched_value: str


@dataclass(frozen=True)
class JournalLineRule:
    """One line from a 3-line journal pattern (20 static fields + 4 amount_rule slots)."""

    line_number: int
    is_enabled: bool
    debit_amount_rule: str
    debit_tax_rule: str
    credit_amount_rule: str
    credit_tax_rule: str
    static_fields: dict[str, str] = field(default_factory=dict)
