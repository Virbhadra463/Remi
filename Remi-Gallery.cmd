@echo off
cd /d "%~dp0"
set NEXT_TELEMETRY_DISABLED=1
if not exist .remi-build\BUILD_ID (
  call npm.cmd run build
  if errorlevel 1 goto error
)
uv run --locked python -m scripts.gallery
if not errorlevel 1 exit /b
:error
pause
