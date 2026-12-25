@echo off
setlocal
REM Launch 211_D Receipt AI-OCR Browser App (supports --data-dir, --mode simple, --port, etc.)
"%~dp0.venv\Scripts\python.exe" -m web %*
