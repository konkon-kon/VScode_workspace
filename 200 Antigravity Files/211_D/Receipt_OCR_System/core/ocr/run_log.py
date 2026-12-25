"""Privacy-safe lightweight JSONL run log for tracking local VLM OCR quality."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path


@dataclass(frozen=True)
class OcrRunLogEntry:
    """Single privacy-safe metadata row (never contains receipt images or personal text)."""

    timestamp: str
    model: str
    quantization: str
    latency_ms: int
    json_valid: bool
    tax_check_passed: bool
    store_matched_by: str
    human_corrected: bool = False
    corrected_fields: tuple[str, ...] = ()


def make_utc_timestamp() -> str:
    """Return current UTC timestamp in ISO-8601 seconds format."""
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def append_run_log(log_path: Path, entry: OcrRunLogEntry) -> None:
    """Append one JSONL metadata row without images, store names, or receipt text."""
    log_path.parent.mkdir(parents=True, exist_ok=True)
    record = {
        "timestamp": entry.timestamp,
        "model": entry.model,
        "quantization": entry.quantization,
        "latency_ms": entry.latency_ms,
        "json_valid": entry.json_valid,
        "tax_check_passed": entry.tax_check_passed,
        "store_matched_by": entry.store_matched_by,
        "human_corrected": entry.human_corrected,
        "corrected_fields": list(entry.corrected_fields),
    }
    line = json.dumps(record, ensure_ascii=False) + "\n"
    with log_path.open("a", encoding="utf-8") as handle:
        handle.write(line)


def read_run_log(log_path: Path) -> list[OcrRunLogEntry]:
    """Read all JSONL metadata rows from log_path (returns empty list if missing)."""
    if not log_path.is_file():
        return []

    entries: list[OcrRunLogEntry] = []
    for raw_line in log_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line:
            continue
        decoded = json.loads(line)
        corrected = decoded.get("corrected_fields") or []
        entries.append(
            OcrRunLogEntry(
                timestamp=str(decoded.get("timestamp", "")),
                model=str(decoded.get("model", "")),
                quantization=str(decoded.get("quantization", "")),
                latency_ms=int(decoded.get("latency_ms", 0)),
                json_valid=bool(decoded.get("json_valid", False)),
                tax_check_passed=bool(decoded.get("tax_check_passed", False)),
                store_matched_by=str(decoded.get("store_matched_by", "")),
                human_corrected=bool(decoded.get("human_corrected", False)),
                corrected_fields=tuple(str(item) for item in corrected),
            )
        )
    return entries
