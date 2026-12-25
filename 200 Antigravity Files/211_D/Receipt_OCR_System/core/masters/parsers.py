"""Deterministic pure-Python parsers for finalized COA & Store Alias .txt files."""

from __future__ import annotations

import re
import unicodedata
from pathlib import Path

from core.masters.models import AccountEntry, StoreEntry, SubAccountEntry

IGNORE_START_MARKER = ">>>>> Ignore Start <<<<<"
IGNORE_END_MARKER = ">>>>> Ignore End <<<<<"

_INVOICE_EXACT_RE = re.compile(r"^T\d{13}$")
_PHONE_EXACT_RE = re.compile(r"^0\d{1,4}[-\s(]*\d{1,4}[-\s)]*\d{3,4}$")


class MasterParseError(ValueError):
    """Raised when a master .txt file violates the finalized line format."""


def strip_ignored_blocks(lines: list[str], source_file: Path) -> list[tuple[int, str]]:
    """Drop lines between Ignore Start/End markers while preserving 1-based line numbers."""
    kept: list[tuple[int, str]] = []
    ignoring = False
    ignore_start_line = 0

    for line_number, line in enumerate(lines, start=1):
        if IGNORE_START_MARKER in line:
            ignoring = True
            ignore_start_line = line_number
            continue
        if IGNORE_END_MARKER in line:
            ignoring = False
            continue
        if not ignoring:
            kept.append((line_number, line))

    if ignoring:
        raise MasterParseError(
            f"Failed to parse {source_file}: unclosed '{IGNORE_START_MARKER}' "
            f"starting at line {ignore_start_line}."
        )

    return kept


def _clean_text(value: str) -> str:
    return value.replace("\u3000", " ").replace("\t", " ").strip()


def _is_separator_or_header(stripped: str) -> bool:
    if not stripped or stripped.startswith("#"):
        return True
    if stripped.replace("-", "") == "":
        return True
    return stripped.startswith("コード")


def parse_coa_file(
    path: Path,
) -> tuple[list[tuple[int, AccountEntry]], list[tuple[int, SubAccountEntry]]]:
    """Parse swappable COA_Codes_xxxx.txt into main accounts and subaccounts."""
    if not path.is_file():
        raise FileNotFoundError(f"COA master file not found: {path}")

    raw_lines = path.read_text(encoding="utf-8-sig").splitlines()
    active_lines = strip_ignored_blocks(raw_lines, path)

    accounts: list[tuple[int, AccountEntry]] = []
    subaccounts: list[tuple[int, SubAccountEntry]] = []
    seen_account_codes: set[str] = set()
    seen_subaccount_keys: set[tuple[str, str]] = set()

    in_subaccounts = False
    current_category = ""
    current_parent_code = ""
    current_parent_name = ""

    for line_number, raw_line in active_lines:
        stripped = _clean_text(raw_line)
        if _is_separator_or_header(stripped):
            continue

        if stripped == "補助科目":
            in_subaccounts = True
            continue

        if stripped == "勘定科目":
            continue

        if not stripped[0].isdigit():
            if not in_subaccounts:
                current_category = stripped
            continue

        if "\t" not in raw_line:
            raise MasterParseError(
                f"Failed to parse {path} line {line_number}: expected Code<TAB>Name, "
                f"got {raw_line!r}."
            )

        code_part, name_part = raw_line.split("\t", 1)
        code = _clean_text(code_part)

        if not in_subaccounts:
            if code in seen_account_codes:
                raise MasterParseError(
                    f"Failed to parse {path} line {line_number}: "
                    f"duplicate account code {code!r}."
                )
            seen_account_codes.add(code)

            short_tag = ""
            if "|" in name_part:
                name_raw, tag_raw = name_part.split("|", 1)
                name = _clean_text(name_raw)
                short_tag = _clean_text(tag_raw)
            else:
                name = _clean_text(name_part)

            accounts.append(
                (
                    line_number,
                    AccountEntry(
                        code=code,
                        name=name,
                        category=current_category,
                        short_tag=short_tag,
                    ),
                )
            )
            continue

        if "---" in name_part:
            current_parent_code = code
            current_parent_name = _clean_text(name_part.split("---", 1)[0])
            continue

        if not current_parent_code:
            raise MasterParseError(
                f"Failed to parse {path} line {line_number}: subaccount {code!r} appeared "
                "before any parent header (e.g., '1020\\t普通預金 ---')."
            )

        sub_key = (current_parent_code, code)
        if sub_key in seen_subaccount_keys:
            raise MasterParseError(
                f"Failed to parse {path} line {line_number}: duplicate subaccount code "
                f"{code!r} under parent account {current_parent_code!r}."
            )
        seen_subaccount_keys.add(sub_key)

        subaccounts.append(
            (
                line_number,
                SubAccountEntry(
                    parent_account_code=current_parent_code,
                    parent_account_name=current_parent_name,
                    code=code,
                    name=_clean_text(name_part),
                ),
            )
        )

    return accounts, subaccounts


def _extract_invoice_number(segment: str) -> str | None:
    normalized = unicodedata.normalize("NFKC", segment).upper()
    if _INVOICE_EXACT_RE.match(normalized):
        return normalized
    return None


def _is_phone_number(segment: str) -> bool:
    normalized = unicodedata.normalize("NFKC", segment)
    if not _PHONE_EXACT_RE.match(normalized):
        return False
    digits = re.sub(r"\D", "", normalized)
    return 9 <= len(digits) <= 11


def _parse_store_line(raw_line: str, path: Path, line_number: int) -> StoreEntry:
    if ":" not in raw_line:
        raise MasterParseError(
            f"Failed to parse {path} line {line_number}: expected 'StoreKey : ...', "
            f"got {raw_line!r}."
        )

    raw_key, raw_rhs = raw_line.split(":", 1)
    store_id = _clean_text(raw_key)
    if not store_id:
        raise MasterParseError(
            f"Failed to parse {path} line {line_number}: store key before ':' is empty."
        )

    canonical_name = store_id.split("_", 1)[1].strip() if "_" in store_id else store_id
    is_special = store_id.startswith("Zz")

    parts = raw_rhs.split("|")
    default_patterns = tuple(
        token for token in (_clean_text(item) for item in parts[0].split(",")) if token
    )

    invoice_number = ""
    phone_number = ""
    aliases: list[str] = []
    seen_aliases: set[str] = set()

    for raw_segment in parts[1:]:
        cleaned = _clean_text(raw_segment)
        if not cleaned:
            continue

        invoice_match = _extract_invoice_number(cleaned)
        if invoice_match is not None and not invoice_number:
            invoice_number = invoice_match
            continue

        if _is_phone_number(cleaned) and not phone_number:
            phone_number = unicodedata.normalize("NFKC", cleaned)
            continue

        folded = cleaned.casefold()
        if folded in seen_aliases:
            continue
        seen_aliases.add(folded)
        aliases.append(cleaned)

    return StoreEntry(
        store_id=store_id,
        canonical_name=canonical_name,
        aliases=tuple(aliases),
        invoice_number=invoice_number,
        phone_number=phone_number,
        default_patterns=default_patterns,
        is_special=is_special,
    )


def parse_store_alias_file(path: Path) -> list[tuple[int, StoreEntry]]:
    """Parse swappable StoreName_Code_Alias_xxxx.txt into typed StoreEntry records."""
    if not path.is_file():
        raise FileNotFoundError(f"Store alias master file not found: {path}")

    raw_lines = path.read_text(encoding="utf-8-sig").splitlines()
    active_lines = strip_ignored_blocks(raw_lines, path)

    stores: list[tuple[int, StoreEntry]] = []
    seen_store_ids: set[str] = set()

    for line_number, raw_line in active_lines:
        stripped = _clean_text(raw_line)
        if not stripped or stripped.startswith("#"):
            continue

        entry = _parse_store_line(raw_line, path, line_number)
        folded_id = entry.store_id.casefold()
        if folded_id in seen_store_ids:
            raise MasterParseError(
                f"Failed to parse {path} line {line_number}: "
                f"duplicate store key {entry.store_id!r}."
            )
        seen_store_ids.add(folded_id)
        stores.append((line_number, entry))

    return stores
