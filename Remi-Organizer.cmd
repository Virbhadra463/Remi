@echo off
cd /d "%~dp0"
uv run --locked python -m api.organizer
if errorlevel 1 pause
