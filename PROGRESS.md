# Phase 1 checkpoint · 2026-12-16

F00 passed. Initial verified snapshot is c7f9886. Use git log -1 for the latest checkpoint and origin/main on GitHub (Virbhadra463/Remi) for shared history. F01 passed with live read-only Drive access. No indexing started.

## F01 results

- Windows baseline and final npm run verify passed. Ruff, strict mypy, 13 pytest tests (11 Drive fixture tests), ESLint, tsc, production build and both local HTTP states passed. Existing Starlette test adapter warning remains.
- Live read-only verification found 2,498 images across 9 folders on 9 pages and verified one image in memory. A second metadata-only scan with 200-item pages used 18 pages and returned 2,498 unique image IDs. The default ignored credential path works. No photos saved or indexed.

## F00 results

- Remi rename verified via init.ps1 including live offline and connected states. No deployment or Drive access.

- Empty directory at baseline. Reviewed the harness course before git init. Created the operating manual, architecture and product docs, decision log, tracker, locked environments and local status page.
- The first npm ci started before package-lock.json existed. After npm install finished, the complete Windows init.ps1 passed with Node 22.19, npm 10.9.3 and uv 0.10.10 managing Python 3.12.13.
- Ruff, mypy, pytest (2 passed), ESLint, tsc and Next.js production build passed. scripts/verify.py observed API unavailable on the live page, then HTTP 200 at /health and API connected on refresh. Temporary servers exited.
- Bash syntax checked only. No Unix runtime or interactive browser test. npm warned about ESLint 9 support and Starlette warned about the httpx test adapter. Review compatible replacements during tooling maintenance.

## Next feature F02

1. Follow AGENTS.md startup. Future test filenames in feature_list.json are planned and must be created with each item.
2. The supplied folder ID is in ignored .env.local on this PC. On another machine restore it privately. The organizer created and owns the folder. Use the dedicated Viewer service account in docs/DRIVE.md. Credential files stay outside version control.
3. F02 requires organizer-triggered incremental indexing only. Test idle uploads, manual start and manual resume in low-impact mode. Local execution and Turso remain proposals. No indexing until F02 and consent. Use a small approved real batch before expanding.
4. Remi design reference captured in docs/PRODUCT.md. Vercel Hobby and Render Free only. Resolve durable storage before hosted indexing and test inference memory and download quotas before release.
