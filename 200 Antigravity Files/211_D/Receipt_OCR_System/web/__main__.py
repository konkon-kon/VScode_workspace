"""CLI launcher for the unified dual-mode Browser App (python -m web)."""

from __future__ import annotations

import argparse
import threading
import webbrowser
from pathlib import Path

import uvicorn

from core.settings import load_settings
from web.app import create_app
from web.service import ReceiptAppService


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse CLI options including --data-dir to keep real receipts outside VScode_workapace."""
    parser = argparse.ArgumentParser(
        prog="python -m web",
        description="Launch the 211_D Receipt AI-OCR Browser App (?mode=full / ?mode=simple).",
    )
    parser.add_argument(
        "--data-dir",
        type=Path,
        default=None,
        help="External live data folder (overrides APP_DATA_DIR in .env).",
    )
    parser.add_argument("--host", type=str, default=None, help="Bind host (default from .env).")
    parser.add_argument("--port", type=int, default=None, help="Bind port (default from .env).")
    parser.add_argument(
        "--mode",
        choices=("full", "simple"),
        default="full",
        help="Initial UI mode to open in browser.",
    )
    parser.add_argument(
        "--no-browser",
        action="store_true",
        help="Do not open the browser tab automatically.",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = parse_args(argv)
    settings = load_settings(cli_data_dir=args.data_dir)
    host = args.host or settings.web_host
    port = args.port or settings.web_port
    url = f"http://{host}:{port}/?mode={args.mode}"

    print(f"[211_D] Data dir: {settings.data_dir} ({settings.data_dir_source})")
    print(f"[211_D] COA master: {settings.coa_file_path}")
    print(f"[211_D] Store master: {settings.store_alias_file_path}")
    print(f"[211_D] Listening on: {url}")

    service = ReceiptAppService(settings)
    app = create_app(service)

    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    uvicorn.run(app, host=host, port=port, log_level="info")


if __name__ == "__main__":
    main()
