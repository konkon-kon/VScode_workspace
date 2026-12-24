@echo off
cd /d "%~dp0"
echo Starting Project 233 — Visual Schedule ^& Recurring Event Manager...
python -m web.server --port 8233 %*
pause
