"""Swappable COA & Store/Alias master repository (formats finalized 2026-12-25)."""

from core.masters.alias_updater import AliasValidationError, validate_new_alias
from core.masters.loader import (
    FileMasterRepository,
    InMemoryMasterRepository,
    MasterFormatNotFinalizedError,
    PlaceholderMasterRepository,
)
from core.masters.lookalike_audit import audit_kanji_katakana_lookalikes
from core.masters.models import (
    AccountEntry,
    LookalikeWarning,
    MasterRepository,
    StoreEntry,
    SubAccountEntry,
)
from core.masters.parsers import (
    MasterParseError,
    parse_coa_file,
    parse_store_alias_file,
)

__all__ = [
    "AccountEntry",
    "AliasValidationError",
    "FileMasterRepository",
    "InMemoryMasterRepository",
    "LookalikeWarning",
    "MasterFormatNotFinalizedError",
    "MasterParseError",
    "MasterRepository",
    "PlaceholderMasterRepository",
    "StoreEntry",
    "SubAccountEntry",
    "audit_kanji_katakana_lookalikes",
    "parse_coa_file",
    "parse_store_alias_file",
    "validate_new_alias",
]
