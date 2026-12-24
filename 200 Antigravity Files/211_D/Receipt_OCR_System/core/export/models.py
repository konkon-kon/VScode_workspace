"""Typed Pydantic models for JSON accounting export profiles."""

from __future__ import annotations

from pydantic import BaseModel, Field


class TaxRateDefinition(BaseModel):
    """One configurable tax rate entry inside export_profiles/*.json."""

    code: str
    rate_percent: int = Field(ge=0)
    label: str
    tax_category_purchase: str


class ExportProfile(BaseModel):
    """Complete accounting software CSV specification loaded from JSON."""

    profile_id: str
    display_name: str
    encoding: str
    delimiter: str = ","
    newline: str = "\r\n"
    date_format: str
    weekdays_jp: list[str]
    default_daily_tax_mode: str = "TAX_TOTAL"
    tax_rates: list[TaxRateDefinition]
    defaults: dict[str, str] = Field(default_factory=dict)
    columns: list[str]

    @property
    def max_tax_rate_percent(self) -> int:
        if not self.tax_rates:
            return 0
        return max(rate.rate_percent for rate in self.tax_rates)
