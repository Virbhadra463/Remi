    # Decisions

## 2026-12-16 · F00

- Follow [Learn Harness Engineering](https://walkinglabs.github.io/learn-harness-engineering/en/) with a short operating manual, separate product and architecture notes, a dependency-ordered tracker and executable checks. Reject a conversation-only handoff because it loses verification history.
- Use one repository with Next.js at the root and FastAPI in api/. A separate orchestration framework adds little for two processes. Use npm and uv lockfiles with Python 3.12. Defer ML packages and shadcn/ui components until their features to keep the baseline small.
- Test production HTML against a real API and a missing API. A mocked health response alone would miss integration failures. Browser interaction tests belong with interactive features.
- Target a hosted server with persistent SQLite storage per user preference. Bind only to loopback during setup. No public deployment or provider selected.
- Keep the supplied Drive root ID in ignored .env.local. Do not embed it in code or documentation. Confirm folder ownership and access before choosing OAuth or an explicitly shared service account. No credentials are needed for setup.

## 2026-12-16 · Remi and hosting constraints

The owner created the shared Drive folder. Keep source access read-only. The name Remi comes from reminiscence. The supplied reference guides the future search screen.

Use [Vercel Hobby](https://vercel.com/docs/plans/hobby) for Next.js and [Render Free](https://render.com/docs/free) for FastAPI. Budget is INR 0. Do not enable paid resources, automatic upgrades or billable overages. Free web services lose SQLite files on spin-down, restart and redeploy. [Persistent disks](https://render.com/docs/disks) require paid hosting. Durable storage remains unresolved. Get approval before changing the architecture. Do not put biometric data in the shared photo folder or Git.

## Rolling review previews

Keep up to twelve upcoming images in the open review dialog. Match the backend's three processing slots to avoid flooding Drive with requests that may become irrelevant after feedback. Show the existing thumbnail immediately, but only place the frame on an enlarged preview because thumbnail cropping can differ. Retain no enlarged previews on disk. Slow connections can still fall behind.

## Persistent gallery previews

The organizer approved local thumbnail storage and periodic validation to reduce repeated Drive calls. Separate the disposable JPEG database from biometric storage so published snapshots stay unchanged. Limit cached authorization to ten minutes, refresh in the background during use and keep live checks for enlargements and originals. This supersedes per-request remote validation for small tiles only.

## Thumbnail latency

Use a 32 MiB in-process cache and reusable connections for the single local gallery. Redis would add another service and move private thumbnail data outside the organizer process. Drive checks remain mandatory on every API request. Limit the browser's one-use preload to 20 seconds and avoid fetching originals speculatively. A thumbnail already delivered to the browser can still be shown during that interval.

## Adaptive downloads

Keep Balanced as the low-impact default. Expose Adaptive separately so an organizer can choose higher bandwidth and memory use at a manual start or resume. Start at 12 under normal memory conditions. Probe in steps of four over 40 attempts, favoring lower concurrency within a 5% throughput difference. Respond to retries and memory pressure sooner. A fixed 20-reader setting could commit extra RAM and bandwidth even on a saturated connection. Keep the same CPU extractor, SQLite schema and batch identity.

## Indexing speed

Four already indexed photos took 2.29–3.11 seconds each to fetch and 0.18–0.27 seconds each to decode and process on CPU. OpenCV 5.1 detected the RTX 4050 via OpenCL but warned that its graph engine could not honor the requested target. Keep the working CPU models and version. Avoid a driver or runtime change during an active batch. Use separate sessions for overlapping reads, bounded at four to limit memory and Drive request pressure. Default to two.

## Manual indexing

The organizer controls when processing consumes resources. One click starts one incremental run. Uploads and restarts leave the indexer idle. This replaces periodic scans and automatic catch-up.

## 2026-12-16 · F01 Drive access

Use a dedicated service account with Viewer sharing on the trip folder and drive.readonly scope. This avoids storing an organizer-wide personal refresh token. Use Google Auth with requests against Drive v3. Keep verification local to the operator while friend access is unfinished. Skip shortcuts to avoid traversing unrelated trees. Use Pillow now for one in-memory verification. No biometric processing.

## 2026-12-16 · F02 organizer and storage

The owner approved YuNet and SFace instead of InsightFace default pretrained models, whose [terms](https://pypi.org/project/insightface/) limit use to non-commercial research. Use pinned [YuNet](https://github.com/opencv/opencv_zoo/tree/main/models/face_detection_yunet) and [SFace](https://github.com/opencv/opencv_zoo/tree/main/models/face_recognition_sface) with the CPU build of OpenCV. The owner confirmed consent for the current collection. Reconfirm for each manual run because new uploads can include other people.

Keep the desktop controls and working SQLite index on the organizer PC. Use its OS account boundary to avoid a public control route. The initial 50-photo cap limits load and allows review. The approved hosted option is a separate Turso Free libSQL database holding an explicitly published encrypted snapshot. Keep the encryption key independent. No automatic sync or paid services.

## F02 camera formats and recovery

Live files exposed unsupported HEIC and DNG formats. Decode in memory with pillow-heif and rawpy. Keep working JPEG results and the saved queue. The explicit retry action attempts only failed and pending entries matching the saved content and model.

## F03 local preview

Owner requested moving on while final F02 performance and visual review remain outstanding. Keep both tracker items unpassed until verified. Use temporary per-user references so selfie data stays out of SQLite, logs and hosted snapshots. Provide a local one-time check before the Phase 3 gallery.

## F04 private gallery

The owner requested Phase 3 and access to the indexed collection. Keep All photos organizer-only. Use a fresh loopback session per launch and never send Drive credentials or the thumbnail URLs to the browser. Use locally bundled Gaegu and DM Sans for the scrapbook design. The browser records three silent seconds or accepts a local clip. Sending a selected frame avoids storing video and preserves the existing consent-gated matcher. Remote friends and deployment remain out of scope for this checkpoint.

## Phase 5 downloads

Use the existing organizer-only API and live Drive checks to keep access consistent with previews. Stream uncompressed ZIP entries after checking each original to avoid a second album on disk. The browser uses a writable file when supported and falls back to a Blob. Preserve missing positions in the archive because a streaming response cannot change its HTTP status after the first entry. Keep names portable and use .bin for unrecognized extensions.

## Session checks

Keep npm run verify as the single verification suite. A Make target and a Windows batch entry point let contributors follow the same routine without installing Make on Windows.

## Phase 4 review

Keep feedback in the active search so corrections never retrain the model or change other searches. Reject individual faces to preserve other people in group photos. Keep capture-time suggestions separate because nearby shots may show different people. Isolate production builds in .remi-build so development output cannot overwrite the launcher build.

## 2026-12-17 · Short review

Keep the original Likely cutoff of 0.40. After an explicit Yes, require at least 0.14 positive support, a 0.07 lead over negative support and a refined score of 0.52 for automatic confirmation. Stronger agreement reduces the selfie score needed down to the Likely cutoff. These are provisional heuristics. Automatic results never supply examples or time anchors, so a mistake cannot spread through repeated automatic votes. Show them separately marked inside Confirmed and recalculate on correction or Undo.

Limit prompts to three face confirmations or ten likely-match answers per page session. Keep manual checks optional and allow one-click selection of the confirmed group.

## 2026-12-17 · Hosted preview

Use a separate hosted entry point on Render Free and call it directly from Vercel to avoid relaying originals or ZIPs through a frontend function. Use a single process, exact production origin, verified Google claims and one-hour memory-only sessions. Each approved account can browse the trip album. Per-session keys and search references remain isolated. Keep indexing local and require deliberate encrypted publication and restart for updates. Leave Drive link sharing unchanged at the owner's request. The original Drive URL bypasses Remi authentication.
## 2026-12-17 · Open registration

The owner reversed the temporary open registration decision and chose approved emails only. Keep REMI_OPEN_REGISTRATION false and maintain the list in Render, outside Git. Redeploying clears the previous sessions. Open access requires an explicit future request.
## 2026-12-18 · Videos

List videos on demand using Drive metadata, independently of the SQLite face index. Include camera preview files with clear labels. Validate session, folder membership and revision for each original. Stream chunks with incremental checksum checks and ZIP64 to keep server memory independent of recording size. Use browser decoding on explicit play and keep original downloads available when the codec is unsupported.

## 2026-12-18 | Rotation and folder browsing

Keep older records usable and make the four-pass recheck opt-in to avoid a surprise full download. Map detections to original coordinates before removing overlaps. Resolve album paths from the authorized Drive listing so moving photos between folders needs no biometric reindex. Use session keys to distinguish folders with identical names. Prefer capture dates because upload order can differ from trip order.

## 2026-12-18 | Video viewing

Use a direct new-tab Drive link per authorized clip to avoid sending entire originals through Render for playback. This exposes shareable file links to album members. Drive governs access outside Remi. Keep the download relay for deliberate saves and ZIPs.

## 2026-12-18 | Optional clothing suggestions

Use organizer-only [YOLOX Nano](https://github.com/Megvii-BaseDetection/YOLOX) (Apache 2.0) and [OSNet x0.25 ONNX](https://huggingface.co/anriha/osnet_x0_25_msmt17) (MIT model card). The [original weights](https://huggingface.co/kaiyangzhou/osnet) also list MIT. CPU inference with the existing OpenCV runtime avoids a separate GPU installation. Pinned downloads are optional. Keep the local database private and include new tables in the existing encrypted manual snapshot.

Require separate organizer and search consent. Use a strong raw face score or manual face confirmation and an unambiguous person box as the reference. Compare appearance and two clothing colour histograms. Exclude visible faces on candidate bodies and conflicting known days. Nearby timestamps and matching folders add support. Limit the separate list to 48 photos. Clothing alone cannot train the face ranking, start a chain of confirmations or anchor time suggestions. Thresholds are provisional until organizer review.

## 2026-12-18 | Trusted browser

The owner approved a fixed 30-day sign-in and encrypted face reference for a private browser. Hosted Google sign-in now remembers the browser automatically at the owner's request. Show a shared-device sign-out reminder and retain explicit selfie consent. If the device route is missing, keep the one-hour memory-only fallback. A same-origin HttpOnly cookie avoids exposing the persistent credential to page scripts and relying on cross-site cookies. Keep media traffic direct to Render. Store a revocable grant in a separate Turso table so app restarts and album publication preserve it. Save only the face vector and outfit preference for matching. Discard the original image and keep feedback in session memory. A new Google login supersedes the old grant. Deleting the reference retains access. Signing out revokes both.

## 2026-12-18 | ZIP throughput

Use a four-photo rolling window and preserve Drive access, ancestry and checksum checks on every original. Avoid unbounded queues and whole-video buffering on the free server. The window trades some first-file latency for shorter overall transfers. Prefer the size metadata already returned by Drive for approximate progress and throttle updates to avoid repeatedly rendering large galleries. No change to total original byte traffic.
