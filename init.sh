#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
export NEXT_TELEMETRY_DISABLED=1
uv sync --locked
npm ci --no-audit --no-fund
if command -v make >/dev/null 2>&1; then
    make check
else
    npm run verify
fi
