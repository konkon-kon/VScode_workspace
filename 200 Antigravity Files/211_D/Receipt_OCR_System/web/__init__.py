"""Versions 1 & 2 unified web app package (?mode=full vs ?mode=simple)."""

from web.app import create_app
from web.modes import UiMode, UiModeConfig, resolve_ui_mode
from web.service import ReceiptAppService

__all__ = [
    "ReceiptAppService",
    "UiMode",
    "UiModeConfig",
    "create_app",
    "resolve_ui_mode",
]
