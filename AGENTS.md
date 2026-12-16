# Remi operating manual

## Start here
1. Read this file and [product requirements](docs/PRODUCT.md).
2. Review [architecture](docs/ARCHITECTURE.md) for affected boundaries.
3. Read PROGRESS.md, DECISIONS.md and feature_list.json.
4. Inspect git status --short and git log -5 --oneline.
5. Stop any local Next development server using this checkout before rebuilding.
6. Run the initialization command below and record baseline failures.
7. Choose one pending item whose dependencies passed. Set it in_progress.
8. State its acceptance criteria and scope before implementation.

## Environment
- Use Node 22.19 with npm 10, uv and Git. uv manages Python 3.12.
- Windows users run powershell -NoProfile -ExecutionPolicy Bypass -File .\init.ps1
- On Unix run sh init.sh from the root.
- Both scripts sync locked dependencies and run the full verification suite.
- Rerun npm run verify after edits. On Windows use npm.cmd.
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

## Verification
- Add the feature-specific test listed in the tracker as part of each feature.
- Run lint, type checks, tests, production build and HTTP smoke via npm run verify.
- Exercise the actual user path and failure paths. Inspect UI changes in a browser.
- Keep local tests independent of private credentials.
- Record private integration results as sanitized counts and outcomes only.
- Investigate failing checks. Never weaken assertions to pass.
- Only set passed with successful commands, observed evidence and ISO testedAt.
- If blocked, document reproduction and remaining work. Leave untested items pending.

## Close each session
1. Review git diff and git status for generated files or unrelated changes.
2. Update the tracker and PROGRESS.md with outcomes and one clear next step.
3. Record important decisions, reasons and rejected options in DECISIONS.md.
4. Run final checks including tracker validation after evidence updates.
5. Stage only intended files, review git diff --cached --check and commit atomically.
6. Verify clean status and latest commit. Stop at the requested phase boundary.
7. Push verified checkpoints to origin (https://github.com/Virbhadra463/Remi.git). Main tracks origin/main. Never force-push over divergent work.
8. Verify the remote branch SHA matches the local commit. Record any push failure in the handoff.
