# Phase 2 checkpoint · 2026-12-16

F00 passed. Initial verified snapshot is c7f9886. Use git log -1 for the latest checkpoint and origin/main on GitHub (Virbhadra463/Remi) for shared history. F01 passed with live read-only Drive access. F02 awaits manual recovery of the first batch. F03 has not started.

## F02 results

- Read docs/INDEXING.md. The owner approved YuNet and SFace, local SQLite and Turso Free. Consent confirmed for the current collection. Keep manual start and resume only.
- CPU dependencies installed. Both pinned models verified. Synthetic model inference, hidden desktop controls and 19 tests passed. Existing Starlette adapter warning and OpenCV backend warnings remain. No real face accuracy or resource claims yet.
- Live Turso connection and encrypted synthetic round trip passed with isolated test tables removed. No real snapshot published. Local storage is private but unencrypted. The optional hosted snapshot is encrypted and manual.

## F01 results

- Windows baseline and final npm run verify passed. Ruff, strict mypy, 13 pytest tests (11 Drive fixture tests), ESLint, tsc, production build and both local HTTP states passed. Existing Starlette test adapter warning remains.
- Live read-only verification found 2,498 images across 9 folders on 9 pages and verified one image in memory. A second metadata-only scan with 200-item pages used 18 pages and returned 2,498 unique image IDs. The default ignored credential path works. No photos saved or indexed.

## F00 results

- Remi rename verified via init.ps1 including live offline and connected states. No deployment or Drive access.

- Empty directory at baseline. Reviewed the harness course before git init. Created the operating manual, architecture and product docs, decision log, tracker, locked environments and local status page.
- The first npm ci started before package-lock.json existed. After npm install finished, the complete Windows init.ps1 passed with Node 22.19, npm 10.9.3 and uv 0.10.10 managing Python 3.12.13.
- Ruff, mypy, pytest (2 passed), ESLint, tsc and Next.js production build passed. scripts/verify.py observed API unavailable on the live page, then HTTP 200 at /health and API connected on refresh. Temporary servers exited.
- Bash syntax checked only. No Unix runtime or interactive browser test. npm warned about ESLint 9 support and Starlette warned about the httpx test adapter. Review compatible replacements during tooling maintenance.

## Resume F02 only

1. First 50 stopped at 1 JPEG success, 31 invalid_image failures (23 DNG, 8 HEIC), 18 pending. Both formats decoded on real samples after installing rawpy and pillow-heif. No face extraction in diagnostics. Check for an organizer-started batch with uv run --locked python -m scripts.check_index. Never start the batch automatically.
2. The owner launches Remi-Organizer.cmd, confirms consent and clicks Retry + finish batch to process the 49 unfinished photos without changing the test set. Review elapsed time, CPU, sampled peak RAM, photos per minute, failures and face boxes before expanding.
3. Record real results and update F02 only after acceptance. F03 selfie matching and deletion depend on F02. No hosted app deployed.
