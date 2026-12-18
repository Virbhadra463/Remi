# Remi project status

## Next Steps

Verify an invited friend can sign in and complete the [hosted release checks](docs/HOSTING.md). The outfit snapshot is published. The organizer can retry the 11 failed transfers separately.

## ZIP performance

Eight real Drive photos (24,167,551 ZIP bytes) processed locally in 30.33 seconds sequentially and 14.36 and 11.57 seconds with four workers. First bytes arrived in 4.04 seconds sequentially and 7.83 and 5.90 seconds in parallel. The ZIP checksums matched. Peak process memory including the in-memory test output was 128 and 135 MiB respectively. These numbers exclude the hosted connection to a friend. A synthetic 300-file run preserved order and bytes. Mobile browser tests verified 50% progress and remaining time. Earlier F05 human signoff remains open.

## Continuous scrolling

The first Show more click enables automatic loading for photos, match groups and videos in that browser. Only the scrolling preference persists locally. Thumbnails still load near the viewport and downloads use the entire filtered set.

## Friend invitations

Numbered Render lists extend the existing invitation list without exposing or replacing earlier addresses. No personal addresses belong in Git.

## Trusted browsers

F12 now remembers hosted sign-in automatically for 30 days. Chrome verified no checkbox, automatic cookie creation, encrypted-reference consent, reopening and sign-out with mock Google authentication. The full suite passed 59 tests. Chrome passed mocked hosted sign-in, tab close and reopen, deletion and logout. Synthetic Turso storage round-tripped and was removed. The local gallery camera timed out in Chrome and passed in Edge. Real Google account testing remains with invited users.

## Outfit suggestions

F11 implemented. The public OpenCV sample yielded two people in each orientation, averaging 1.21 seconds per input on CPU during a build. This does not establish accuracy on real trip photos. The organizer controls, synthetic consent and search scenarios, 57 tests and Chrome gallery checks passed. No trip batch was started or published. The previous snapshot remains compatible. The local init.ps1 warning persists.

## Rotation and gallery filters

F09 passed the local browser check with synthetic media. A read-only Drive check returned dates for 2,498 photos and eight folders. A sideways sample yielded two faces with rotation enabled. Render denied anonymous metadata access and retained invite-only sign-in. No trip batch or snapshot publication ran. The local init.ps1 has an unrelated stray leading character that caused a startup error. Use make.cmd check directly for verification.

## Video gallery

F10 opens video thumbnails directly in Drive. Chrome verified the new tab, zero original download requests on open, selection and downloads with mock data. A live listing returned 168 clips. MOV, MP4 and LRF samples each returned a Drive viewer page. Codec playback in Drive remains unverified.

The latest listing returned 161 clips (130 MOV, 22 MP4 and 9 LRF). A small sample of each format matched the Drive checksum both individually and in a combined ZIP. Chrome decoded one real MOV and MP4 through the authenticated local relay. Synthetic tests exercised mobile selection, all-video ZIP, unsupported playback, changed content and duplicate names. The entire 7 GiB collection was not downloaded. See [video controls](docs/GALLERY.md#videos).

Initialization encountered the pre-existing init.ps1 typo and ran type checking during creation of the video module. The subsequent checks include the completed module.

## Invite-only Google sign-in

The organizer reported successful Google sign-in. After a brief period of open registration, the organizer requested approved emails only. REMI_OPEN_REGISTRATION is set to false on Render. Tests covered both modes, session isolation, anonymous denial and the mobile sign-in flow. The pre-existing local init.ps1 typo remains unchanged and baseline checks completed despite the first-line warning.

## Hosted preview

Vercel builds the connected main branch. Render Free runs the API with Google sign-in. The encrypted index was manually published and verified. Two local runs of the hosted startup restored 2,498 records from Turso with no saved references. With simulated Google verification, a live Drive preview and original succeeded and an old session was denied after restart. Synthetic access tests cover cross-account keys, consent, logout and deletion.

The organizer chose to keep the original Drive folder available to anyone with its link. No Drive sharing settings changed. Initialization reported the existing local init.ps1 first-line error and continued through 47 baseline tests. The hosted entry point remains separate from local launchers.

## Short review

One Yes now groups supported likely faces in Confirmed. A synthetic test with 263 likely photos promoted 262 after one Yes and verified correction and undo. In a read-only simulation using an indexed reference, one simulated Yes promoted 178 of 257 initial likely photos. This measures grouping volume only. No real votes were saved and no indexing ran.

Edge passed the gallery checks including correction, group selection and both prompt limits. The synthetic camera test now plays and pauses its clip to load the frame before submission.

The existing local init.ps1 edit adds stray characters before the first variable. PowerShell reported an error and continued through baseline verification. Left this unrelated edit untouched.

## Rolling review previews

Windows baseline passed 46 tests. Headless Chrome verified the first thumbnail, 12-photo lookahead, three-request ceiling, updated rankings, reuse, retry and URL cleanup. Inspected the phone-size review dialog. In a separate Chrome session with real Drive images and simulated review actions, the first thumbnail appeared in 48 ms, first enlargement in 27.97 s and five preloaded transitions took 32–91 ms each. Nine of 13 transfers had finished at 100 seconds. The queue cannot eliminate waiting on a slow connection. No face search or real feedback was recorded by this check.

## Persistent thumbnails

All 2,498 indexed revisions matched the Drive listing. A 12-photo pilot and 2,486-photo backfill succeeded. Verified all JPEGs, exact key coverage, SQLite integrity and a repeat run with zero pending. Local preview storage uses 31.7 MiB. Read-only index verification found 3,100 faces and zero pending or failed images. No new recognition run or publication.

After a fresh server launch with a current validation, Chrome finished eight preloads in 216 ms from navigation, showed twelve tiles within 298 ms of opening the album and loaded eight more within 124 ms of scrolling. Single samples only. Expired validation can require live reads. Hidden organizer tests exercised 120 synthetic saves.

## Gallery thumbnails

Windows initialization passed 41 tests before edits. On the same eight real thumbnails the backend took 4.70 s before changes, 3.02 s cold and 1.70 s warm after changes. In a separate Chrome run preloading finished 3.72 s after navigation and the first eight tiles appeared 51 ms after clicking All photos. Measurements are single samples. Active browser tests passed lazy loading, fallback and one-use preload behavior. No indexing or hosted storage changes.

## Repository quick start

Added the root README for Windows setup, gallery use, manual indexing, privacy and troubleshooting. Windows initialization passed 41 tests, lint, types, build and HTTP smoke checks. Verified 10 relative links, six Python entry points, both initialization scripts, check commands and the environment template against the tracked files.

## Adaptive download checkpoint

- Baseline Windows initialization passed 38 tests. The updated Drive and recovery suite passed 24 targeted tests. Hidden desktop checks passed, including a simulated 120-photo Adaptive resume, mode locking, ETA and cleanup of all sessions.
- The same 20 already indexed photos (198 MiB) took 115.47 s at 4 connections, 78.36 s at 12 and 65.80 s at 20. All 60 checksum comparisons passed. These are single transfer-only trials while the current organizer also used the network. No live batch was started, paused or edited. Actual adaptive indexing throughput needs an organizer run.

## F02 speed tuning

- Windows initialization passed 36 tests. A read-only sample of four already indexed originals (12 MiB total) took 9.84 s, 7.07 s and 5.59 s for one, two and four concurrent reads. All checksums matched. These are transfer measurements only. The GPU target was unsupported. No model changes.
- Synthetic tests covered concurrent reads, bounded limits, pause, manual resume, targeted retry and skipped files. Hidden organizer controls passed mode locking, ETA and Turbo resume. The ongoing organizer was left running unchanged.

## Earlier review work

Open Remi-Gallery.cmd and try a fresh consented selfie through review and download. Check the highlighted person in a group photo and the saved original. Earlier F02 evidence below and human accuracy review remain open, so F06 is blocked on formal signoff. Keep indexing manual.

## F06 downloads

- Baseline Windows initialization passed 34 tests. After implementation, 36 passed with lint, types, build and HTTP smoke. The first isolated pytest run lacked temporary directory access. Retrying with normal permissions passed.
- Chrome caught duplicate component keys on viewer navigation. Fixed and reran successfully. Checked mobile layout, original, unavailable file, selected ZIP, all 50 synthetic keys before pagination, match scope and a simulated writable stream. The real OS save dialog was not automated.
- The local proxy rejected an unauthenticated request. One live original and two ZIP entries matched indexed Drive checksums in memory. No full album transfer, reindexing or deployment.

## Session workflow

Follow the clock-in and clock-out sections in AGENTS.md. Initialization and final checks use the same verification suite through `make check` or `.\make.cmd check` in PowerShell. Save each completed unit with a commit explaining the change and its purpose.

## F05 review

- Windows initialization passed with 34 tests, lint, type checks, production build and HTTP smoke. Chrome passed synthetic review, mobile and desktop layout, simulated camera and deletion checks.
- Read-only integration used an existing indexed vector as a stand-in. Skip preserved ranking, Yes confirmed the shot, five time-only suggestions appeared, Undo restored ranking, No excluded the face and deletion cleared the session. Human accuracy remains unverified. No new indexing or deployment.

F00 passed. Initial verified snapshot is c7f9886. Use git log -1 for the latest checkpoint and origin/main on GitHub (Virbhadra463/Remi) for shared history. F01 passed with live read-only Drive access. F02 first batch recovered. Review before expanding. F03 local preview implemented while F02 verification remains open.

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

## F02 remaining verification

1. The first run paused with 31 HEIC/DNG failures. After adding format support the organizer retried successfully. All 50 entries match stored checksums and model versions. The local index contains 84 detections on 43 photos. Seven have no detections. No failures or pending items remain.
2. SQLite and foreign keys, bounding box ranges, detection score ranges and 128-dimensional unit vectors passed scripts.check_index. Counts do not establish recognition accuracy. Review sample boxes and zero-detection photos before expanding.
3. Final retry performance readings were displayed only on the organizer. Capture them if available. Never substitute the failed run's readings. Do not start another run automatically. No real snapshot has been published by the agent. F03 acceptance remains pending.

## F03 and F04

The owner saw one candidate in the desktop selfie check. Correctness remains unconfirmed. Phase 3 requested while F02 and F03 signoff remain open. Local web gallery implemented. Use Remi-Gallery.cmd after building. See docs/GALLERY.md.

- npm run verify passed including 32 tests, lint, type checking, production build and HTTP startup. Chrome with simulated camera and album passed desktop/mobile interaction tests. Reviewed narrow and wide home screens. The browser runner completed with clean shutdown on retry.
- Live organizer session listed 50 opaque keys. One thumbnail and enlarged Drive preview loaded. Missing credentials were denied. Missing consent, blank JPEG and deletion tested through the real web proxy.
- No physical camera or real selfie used by the agent. No deployment or publication.

## Harness verification

Windows init.ps1 ran the new check command successfully, including 34 tests, lint, type checks, build and HTTP smoke. Git Bash validated init.sh syntax. The Unix Make target was not executed on this Windows PC.
