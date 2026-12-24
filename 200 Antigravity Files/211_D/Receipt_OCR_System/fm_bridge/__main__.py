"""CLI entry point for FileMaker 17 Runtime Send Event invocations."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from core import load_settings
from fm_bridge.error_writer import clear_error_file, write_error_file
from fm_bridge.mer_reader import read_pattern_mer_file


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="python -m fm_bridge",
        description="FileMaker 17 Runtime thin bridge calling Project D shared core.",
    )
    parser.add_argument(
        "command",
        choices=["validate-mer"],
        help="Bridge action to execute.",
    )
    parser.add_argument(
        "--mer-file",
        type=Path,
        help="Path to the UTF-8 .mer file exported from FileMaker 17 Runtime.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    settings = load_settings()
    clear_error_file(settings.fm_exchange_dir)

    parser = _build_parser()
    args = parser.parse_args(argv)

    try:
        if args.command == "validate-mer":
            if args.mer_file is None:
                raise ValueError("Missing required --mer-file argument for validate-mer.")
            rows = read_pattern_mer_file(args.mer_file)
            print(f"OK: validated {len(rows)} pattern line(s) from {args.mer_file}")
            return 0
    except Exception as exc:
        write_error_file(settings.fm_exchange_dir, str(exc))
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
