# Architecture

## Running today

The [hosted preview](HOSTING.md) runs a separate FastAPI entry point on Render. It registers private routes only with complete configuration and replaces the loopback dependency with invitation checks. A verified Google token must include a fresh, single-use challenge. Each account has one random session key, held in browser memory. The API scopes opaque links and references to that session. Render restores the authenticated encrypted index to temporary storage on startup. The Vercel frontend calls Render directly for media and disables the local relay. The local entry point below remains loopback-only.

For a trusted browser, the same-origin Next route /device-session relays sign-in, restore and sign-out to Render. A Secure, HttpOnly, SameSite=Lax host-only cookie holds a random device credential for up to 30 days. Only short-lived access tokens reach browser JavaScript. Render looks up the hashed credential and rechecks invitations on restore. The separate remi_devices table stores a keyed account identifier, expiry and AES-GCM encrypted identity, optional face vector and outfit preference. The key is derived from the private index key and Google client ID with separate purpose labels. Neither Google tokens nor original selfies are saved. Publishing an album snapshot leaves this table untouched.

The Next.js App Router renders the [private gallery](GALLERY.md) and checks FastAPI GET /health on loopback. Startup and health checks do not access Drive or the database. The launcher creates a random session key, delivered in a URL fragment and removed from the address bar on load. Browser requests present it in an authorization header to a restricted Next route. Stop the launcher to revoke the session. This is a local single-organizer setup.

FastAPI lists opaque per-session keys from SQLite. Each tile request verifies organizer access and looks up the current revision in the local index. Enlargements and downloads check the live Drive checksum and ancestry. Six thumbnail workers handle live fallback. Three slots limit full-resolution reads and decoding. Camera capture and local clip selection happen in the browser. One selected frame is submitted after consent.

The private local thumbnail database stores JPEGs under hashes of root, file ID and checksum. It also records the credential scope and start time of the last successful recursive Drive listing. Gallery requests trigger a background metadata refresh at most every five minutes after success or 30 seconds after failure. A complete listing replaces the allowlist and removes obsolete thumbnails in one transaction. Missing, mismatched or expired validation (ten minutes) requires live authorization before disk or RAM reuse. No background job indexes photos. The RAM fallback holds up to 32 MiB. Browser preloads expire after 20 seconds.

api/main.py owns the application. tests/ checks the API contract and tracker invariants. scripts/verify.py runs static checks, tests and a production build, then probes both services over HTTP on temporary ports. The smoke check owns and cleans up its processes.

## Organizer Drive check (F01)

See [Drive setup](DRIVE.md). api/check_drive.py loads server-only settings and creates a read-only Google session. api/drive.py validates paginated responses, traverses ordinary folders and limits media reads to IDs from a successful scan. No public endpoints or background triggers. A scan is a point-in-time allowlist. Revalidate membership before serving future user requests.

## Review previews

The review dialog owns a browser queue with the current photo and up to twelve distinct following candidates in review order. It uses the authenticated enlarged preview route with live Drive checks and a maximum of three concurrent requests. The queue reuses in-flight and decoded images by opaque photo key, including when feedback changes the selected face on the same photo. The face outline uses the enlarged image dimensions. Closing the dialog or dropping a candidate aborts the browser fetch and releases the object URL. A queued preview older than two minutes is refreshed when promoted.

## Local original downloads

The separate /api/videos routes use a live recursive listing, session-bound keys and the same album permissions. The authorized listing includes a Google Drive viewer URL with the file ID and optional resource key for each video. Opening it leaves Remi and uses Drive permissions. GET /api/videos/{key} returns a validated Drive poster. POST /api/videos/download handles individual files and ZIPs. A new listing replaces the in-memory video inventory. No videos go through the photo extraction pipeline.

POST /api/download accepts 1 to 10,000 unique opaque keys and an archive flag. The loopback organizer catalog authorizes the entire selection before streaming. Each original requires fresh Drive ancestry and revision checks plus media size and checksum verification. ZIP entries use original bytes with portable filenames. Four shared worker slots fetch photos in parallel using separate Drive sessions. Each slot holds at most one prefetched original of up to 8 MiB, with the permit held until the entry is drained. Larger files and unknown sizes wait until their turn. Two additional foreground slots cover these and the sequential fallback for competing archives. Selection order determines names and missing positions. Video bodies remain sequential and chunked. The ZIP comment reports missing counts at the end of the stream. The browser checks this marker before completing the save. Friend access remains a release prerequisite.

## Planned boundaries

- app/ uses TypeScript, Tailwind and shadcn/ui as controls become necessary. Keep hooks and API client separate. Never expose Google credentials or raw embeddings.
- api/ routes delegate to services for Drive API v3, indexing, matching and zipfile. Keep authorization middleware and SQLite queries separate. Use one backend with one indexing writer. Target Vercel Hobby for Next.js and Render Free for FastAPI. Render local SQLite is temporary. The approved durable copy is an encrypted, manually published Turso Free libSQL snapshot. Live verification remains pending.
- Organizer-only operations connect Drive, start/resume indexing and read aggregate status. Resolve only authorized descendants of the configured root. Handle page tokens, file changes and permission failures. Require an authenticated organizer action for each start or resume. Reject overlapping runs. Each start performs one paginated metadata scan of the folder tree and processes the resulting batch, then stops. No background polling, upload triggers or automatic restart. Resume only the saved batch on explicit request. Compare Drive ID and content checksum against successful records before fetching bytes. A rename or move within the tree only updates metadata. Replace changed content transactionally. Commit each successful result including zero faces. Retry failures separately. Reconcile removals only after complete scans and check access before serving. For local runs, start with one image at a time and two inference threads, then measure performance. A future Drive changes cursor can reduce listing work if needed.
- Pillow and OpenCV decode and orient in memory. OpenCV YuNet detects faces and five landmarks. SFace produces normalized 128-element embeddings. Persist successful file data transactionally. Discard raw temporary images.
- Authenticated friend operations cover consent, reference upload/deletion, search, feedback and original/ZIP downloads. Check ownership and allowed photo IDs on every request. NumPy compares normalized vectors. Timestamp neighbors provide suggestions only.

## Organizer transfer concurrency

The completed metadata scan supplies one inventory for up to four independent Drive sessions in fixed modes or up to 20 in Adaptive. Each session has at most one outstanding read. The indexing thread consumes results in batch order and runs the existing CPU extractor and SQLite writer. Pause stops replenishing the window and waits for active transfers. Uncommitted items remain pending. No worker scans, persists data or starts another batch.

Adaptive uses a per-run limit and a shared event for Drive retries and transport failures. Only the indexing thread changes the limit. It samples available RAM after each attempt and compares throughput every 40 attempts. When reducing the limit it drains the queue before scheduling replacements. Fixed modes bypass the controller. No tuning state or additional photo data is persisted.

## Current indexing tables

See [organizer instructions](INDEXING.md). The desktop entry point owns manual authorization under the local Windows account. api/indexing.py coordinates Drive and api/vision.py. api/index_store.py holds a single-writer lock across one run and commits one photo at a time. photos stores ID, checksum and model, faces holds relative boxes, score and float32 vector, batch stores the last queue and outcomes, failures tracks retry priority. api/hosted.py publishes only on explicit request. Remote storage is independent from the unsynced local index.

## Proposed expanded SQLite tables

| Table | Keys and data |
| --- | --- |
| photos | Drive ID primary key, revision, capture time, MIME type, indexing state |
| faces | ID, photo FK, box, model version, vector blob, quality |
| index_runs | ID, state, checkpoint, counts, sanitized error codes |
| friends | ID, access state, consent version and time |
| reference_faces | ID, friend FK, model version, vector blob |
| feedback | friend FK + face FK unique pair, answer, time |

Index faces by photo and photos by capture time. Tie vectors to model versions. Delete personal references and feedback together. Define collection removal and retention rules before indexing. Never send identifiers, image bytes, filenames or vectors to logs. Keep databases and backups private and outside Git.

## F03 local search preview

Remi-Selfie.cmd opens a consent prompt and reads a selected selfie only after acceptance. It reports a candidate count and drops the temporary reference. No credentials required for this single-user Windows preview. Never expose this checkout to other users.

The optional FastAPI /api/search routes are local development only. They fail closed without REMI_SEARCH_KEYS. Use a separate high-entropy bearer key for each tester and a single worker bound to loopback. Never expose this preview through a proxy. POST a raw selfie up to 12 MiB with an image content type, Authorization Bearer and X-Face-Consent set to yes. GET recomputes suggestions. DELETE clears only the caller's in-memory reference. A server restart clears all references. These routes must stay disabled on hosted instances until friend authorization is verified.

NumPy compares normalized SFace embeddings of the same model in blocks. Return the best eligible face per photo with its normalized box and caller-specific opaque review key. Session feedback adjusts ranking with bounded corrections. The 0.40 likely and 0.26 weaker cutoffs are provisional. POST /api/search/review handles Yes, No, Skip and Undo.

POST /api/search/nearby reads Drive capture times on demand for checksum-matched indexed files. Up to 24 additional shots within 90 seconds of confirmed face matches can appear without a score or box. Time-only confirmations never seed further suggestions or face ranking.
