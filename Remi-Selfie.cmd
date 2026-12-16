@echo off
cd /d "%~dp0"
uv run --locked python -m scripts.try_selfie
if errorlevel 1 pause
