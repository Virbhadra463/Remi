#!/usr/bin/env sh
set -eu
cd "$(dirname "$0")"
export NEXT_TELEMETRY_DISABLED=1
uv sync --locked
npm ci --no-audit --no-fund
npm run verify
