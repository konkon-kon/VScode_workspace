"""Deterministic Unicode audit for visually confusable Japanese OCR characters.

See Obsidian note `888_z   Japanese_OCR_Cautions.md` for background and examples.
"""

from __future__ import annotations

from pathlib import Path

from core.masters.models import (
    AccountEntry,
    LookalikeWarning,
    StoreEntry,
    SubAccountEntry,
)

# High-risk kanji that OCR frequently emits in place of similarly shaped katakana.
LOOKALIKE_KANJI_TO_KATAKANA: dict[str, str] = {
    "\u4e00": "\u30fc",  # 一 -> ー
    "\u4e8c": "\u30cb",  # 二 -> ニ
    "\u516b": "\u30cf",  # 八 -> ハ
    "\u529b": "\u30ab",  # 力 -> カ
    "\u53e3": "\u30ed",  # 口 -> ロ
    "\u5de5": "\u30a8",  # 工 -> エ
    "\u5915": "\u30bf",  # 夕 -> タ
    "\u535c": "\u30c8",  # 卜 -> ト
}


def _is_katakana(char: str) -> bool:
    return "\u30a0" <= char <= "\u30ff"


def _is_halfwidth_katakana(char: str) -> bool:
    return "\uff61" <= char <= "\uff9f"


def _has_adjacent_katakana(text: str, index: int) -> bool:
    left = text[index - 1] if index > 0 else ""
    right = text[index + 1] if index + 1 < len(text) else ""
    return _is_katakana(left) or _is_katakana(right)


def suggest_katakana_twin(text: str) -> str:
    """Replace lookalike kanji adjacent to katakana iteratively until stable."""
    current = list(text)
    while True:
        changed = False
        snapshot = "".join(current)
        for index, char in enumerate(snapshot):
            replacement = LOOKALIKE_KANJI_TO_KATAKANA.get(char)
            if replacement is None:
                continue
            if _has_adjacent_katakana(snapshot, index):
                current[index] = replacement
                changed = True
        if not changed:
            return "".join(current)


def find_lookalike_issues_in_text(text: str) -> list[tuple[str, str]]:
    """Return (issue_code, human_detail) findings for a single string."""
    issues: list[tuple[str, str]] = []
    for index, char in enumerate(text):
        codepoint = f"U+{ord(char):04X}"
        if _is_halfwidth_katakana(char):
            issues.append(("halfwidth_katakana", f"half-width katakana {char!r} ({codepoint})"))
            continue

        katakana_equiv = LOOKALIKE_KANJI_TO_KATAKANA.get(char)
        if katakana_equiv is not None and _has_adjacent_katakana(text, index):
            issues.append(
                (
                    "lookalike_kanji",
                    f"kanji {char!r} ({codepoint}) next to katakana "
                    f"(looks like {katakana_equiv!r})",
                )
            )
            continue

        if char == "\u30fc" and not _has_adjacent_katakana(text, index):
            issues.append(
                (
                    "isolated_prolonged_mark",
                    f"katakana prolonged mark {char!r} ({codepoint}) not adjacent to katakana",
                )
            )

    return issues


def _audit_clean_field(
    warnings: list[LookalikeWarning],
    source_file: Path,
    line_number: int,
    scope: str,
    text: str,
) -> None:
    issues = find_lookalike_issues_in_text(text)
    if not issues:
        return

    suggestion = suggest_katakana_twin(text)
    details = "; ".join(detail for _, detail in issues)
    primary_code = issues[0][0]
    hint = f" Consider using {suggestion!r}." if suggestion != text else ""
    warnings.append(
        LookalikeWarning(
            source_file=source_file,
            line_number=line_number,
            scope=scope,  # type: ignore[arg-type]
            text=text,
            code=primary_code,
            message=(
                f"{source_file.name}:{line_number} [{scope}] {text!r}: {details}.{hint}"
            ),
        )
    )


def _is_katakana_twin_covered(twin: str, store: StoreEntry) -> bool:
    twin_folded = twin.casefold()
    canonical_folded = store.canonical_name.casefold()
    if canonical_folded and (twin_folded == canonical_folded or canonical_folded in twin_folded):
        return True
    return any(existing.casefold() == twin_folded for existing in store.aliases)


def _audit_store_aliases(
    warnings: list[LookalikeWarning],
    store_file: Path,
    line_number: int,
    store: StoreEntry,
) -> None:
    for alias in store.aliases:
        issues = find_lookalike_issues_in_text(alias)
        if not issues:
            continue

        halfwidth = [detail for code, detail in issues if code == "halfwidth_katakana"]
        if halfwidth:
            details = "; ".join(halfwidth)
            warnings.append(
                LookalikeWarning(
                    source_file=store_file,
                    line_number=line_number,
                    scope="store_alias",
                    text=alias,
                    code="halfwidth_katakana",
                    message=(
                        f"{store_file.name}:{line_number} [store_alias] "
                        f"{alias!r} for {store.store_id!r}: {details}."
                    ),
                )
            )

        has_non_halfwidth = any(code != "halfwidth_katakana" for code, _ in issues)
        if not has_non_halfwidth:
            continue

        twin = suggest_katakana_twin(alias)
        if twin != alias and _is_katakana_twin_covered(twin, store):
            continue

        details = "; ".join(detail for code, detail in issues if code != "halfwidth_katakana")
        hint = (
            f" Add clean katakana twin '| {twin}' alongside this OCR alias."
            if twin != alias
            else " Verify whether a clean katakana alias should also be listed."
        )
        warnings.append(
            LookalikeWarning(
                source_file=store_file,
                line_number=line_number,
                scope="store_alias",
                text=alias,
                code="missing_katakana_twin",
                message=(
                    f"{store_file.name}:{line_number} [store_alias] "
                    f"{alias!r} for {store.store_id!r}: {details}.{hint}"
                ),
            )
        )


def audit_kanji_katakana_lookalikes(
    coa_file: Path,
    accounts: list[tuple[int, AccountEntry]],
    subaccounts: list[tuple[int, SubAccountEntry]],
    store_file: Path,
    stores: list[tuple[int, StoreEntry]],
) -> list[LookalikeWarning]:
    """Run deterministic Unicode lookalike checks across parsed COA and store masters."""
    warnings: list[LookalikeWarning] = []

    for line_number, account in accounts:
        _audit_clean_field(warnings, coa_file, line_number, "coa_name", account.name)

    for line_number, subaccount in subaccounts:
        _audit_clean_field(warnings, coa_file, line_number, "subaccount_name", subaccount.name)

    for line_number, store in stores:
        _audit_clean_field(warnings, store_file, line_number, "store_key", store.store_id)
        _audit_store_aliases(warnings, store_file, line_number, store)

    return warnings
