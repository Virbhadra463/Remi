# Decisions

## 2026-12-16 · F00

- Follow [Learn Harness Engineering](https://walkinglabs.github.io/learn-harness-engineering/en/) with a short operating manual, separate product and architecture notes, a dependency-ordered tracker and executable checks. Reject a conversation-only handoff because it loses verification history.
- Use one repository with Next.js at the root and FastAPI in api/. A separate orchestration framework adds little for two processes. Use npm and uv lockfiles with Python 3.12. Defer ML packages and shadcn/ui components until their features to keep the baseline small.
- Test production HTML against a real API and a missing API. A mocked health response alone would miss integration failures. Browser interaction tests belong with interactive features.
- Target a hosted server with persistent SQLite storage per user preference. Bind only to loopback during setup. No public deployment or provider selected.
- Keep the supplied Drive root ID in ignored .env.local. Do not embed it in code or documentation. Confirm folder ownership and access before choosing OAuth or an explicitly shared service account. No credentials are needed for setup.
