"""Swappable COA & Store/Alias master interface (formats are WIP; parsers not hardcoded yet)."""

from core.masters.alias_updater import AliasValidationError, validate_new_alias
from core.masters.loader import (
    InMemoryMasterRepository,
    MasterFormatNotFinalizedError,
    PlaceholderMasterRepository,
)
from core.masters.models import AccountEntry, MasterRepository, StoreEntry

__all__ = [
    "AccountEntry",
    "AliasValidationError",
    "InMemoryMasterRepository",
    "MasterFormatNotFinalizedError",
    "MasterRepository",
    "PlaceholderMasterRepository",
    "StoreEntry",
    "validate_new_alias",
]
