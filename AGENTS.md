# Remi operating manual

## At session start (clock in)
1. Read PROGRESS.md for the current state.
2. Read DECISIONS.md for important decisions.
3. Review [product requirements](docs/PRODUCT.md), [architecture](docs/ARCHITECTURE.md) and feature_list.json.
4. Inspect git status --short and git log -5 --oneline.
5. Follow the user's current request. Otherwise continue from **Next Steps** in PROGRESS.md. For tracked features, choose one whose dependencies passed and mark it in_progress.
6. State the scope and acceptance criteria. Identify targeted checks and record any baseline failures. Skip the full suite at startup.
7. Reuse installed dependencies. Sync only the affected environment if missing, out of sync, or changed since the last install.

## Environment
- Use Node 22.19 with npm 10, uv and Git. uv manages Python 3.12.
- For Python dependencies use `uv sync --locked` when needed. For Node dependencies use `npm ci --no-audit --no-fund` (`npm.cmd` in PowerShell) when needed. Check the corresponding manifests and lockfiles.
- Reserve `init.ps1` and `init.sh` for explicit full setup or recovery. Both reinstall dependencies and run the full suite.
- Stop any local Next development server using this checkout before rebuilding.
- Both check commands run npm run verify. On Unix without Make, use npm run verify directly.
- For manual use run uv run --locked uvicorn api.main:app --host 127.0.0.1 --port 8000
- In another terminal run npm run dev and visit http://127.0.0.1:3000.
- For the authenticated local album use Remi-Gallery.cmd after building. See docs/GALLERY.md and run uv run --locked python -m scripts.check_gallery for UI changes.
- Refresh after starting or stopping the API to check the status.
- Keep configuration local. See .env.example. For the private F01 check read docs/DRIVE.md. Startup and automated tests need no credentials. Read docs/INDEXING.md for manual indexing, private storage and synthetic verification. Never start a trip batch on behalf of the organizer.

## Boundaries
- WIP is one feature. Keep other features unchanged.
- Search existing code before adding modules, utilities or dependencies.
- Keep Next.js presentation separate from API, data and recognition code.
- Use strict TypeScript and typed Python. Validate all external inputs.
- Separate components, hooks, services, routes, middleware and persistence.
- Keep design tokens in app/globals.css. Reuse controls.
- FastAPI owns Google credentials, image bytes and all biometric work.
- Never commit personal data, OAuth tokens, model files or secret settings.
- Use structured events with counts and error codes. Avoid sensitive fields.
- Use actual Drive data for integration, starting with a small approved batch.
- Require consent before biometric processing and enforce access server-side.
- Ask before significant architecture or scope changes.

## Performance
**Going forward, I'll treat performance as a core requirement for Remi.**

- Measure the user-visible bottleneck before optimizing. Compare the same workload before and after, including time to first result and completion time where relevant.
- Parallelize independent work safely. Bound concurrency, memory and bandwidth across users. Avoid redundant transfers, decoding, database queries and UI updates.
- Use caching and prefetching where they improve measured performance. Preserve access checks, freshness, privacy and original quality.
- Account for mobile devices and free hosting limits. Record benchmark conditions, tradeoffs and untested cases. Distinguish measured results from estimates.

## Verification
- Add the feature-specific test listed in the tracker as part of each feature.
- During development, run the smallest relevant checks for each change, such as a focused pytest file, lint on edited files or a TypeScript check.
- Run independent checks and tasks in parallel when safe. Keep tasks that share build output, ports, databases or other writable state sequential.
- Run the full suite once at clock-out for code, dependency, build or runtime changes. It covers lint, types, tests, production build and HTTP smoke. Reuse that build for browser checks. Rerun affected checks after fixes.
- For documentation-only edits, review the diff and validate affected links, examples and structured data. Skip the application build and deployment.
- Exercise the actual user path and failure paths. Inspect UI changes in a browser.
- Keep local tests independent of private credentials.
- Record private integration results as sanitized counts and outcomes only.
- Investigate failing checks. Never weaken assertions to pass.
- Only set passed with successful commands, observed evidence and ISO testedAt.
- If blocked, document reproduction and remaining work. Leave untested items pending.

## Git checkpoints
Commit each completed atomic unit locally as soon as its targeted checks pass. Explain what changed and why in the commit message. Review the staged files and run `git diff --cached --check` before each commit. Keep intermediate checkpoints local so they do not trigger repeated deployments.

## Before session end (clock out)
1. Review git diff and git status for generated files or unrelated changes.
2. For tracked features, update the tracker and PROGRESS.md with outcomes and one clear action under **Next Steps**.
3. Record important decisions, reasons and rejected options in DECISIONS.md.
4. Apply the verification rules above. For the final full suite, run `make check` (Windows PowerShell uses `.\make.cmd check`) after evidence updates. Do not repeat an equivalent successful run on unchanged inputs.
5. Commit all remaining completed work in atomic checkpoints. Stage only intended files.
6. Verify clean status and latest commit. Stop at the requested phase boundary.
7. Push verified checkpoints together once to origin (https://github.com/Virbhadra463/Remi.git). Main tracks origin/main. Never force-push over divergent work.
8. Verify the remote branch SHA matches the local commit. Record any push failure in the handoff.
9. For an authorized release, deploy each affected service once after the whole feature passes. Count Git-triggered deployments and verify production before reporting success.
