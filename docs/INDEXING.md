# Remi organizer

## Optional outfit matching

1. On a fresh organizer PC, install the two checksum-pinned models with `uv run --locked python -m api.outfit_models`. Run `uv run --locked python -m scripts.check_outfits` for a public OpenCV sample benchmark. Neither command reads Drive. Both require internet access.
2. Open **Remi-Organizer.cmd**. Confirm face consent. Check **Enable outfit matching** only if everyone pictured agrees to clothing and body appearance processing, including encrypted publication if used. Leave the full batch unchecked for a first test. Choose **Index new photos** to scan at most 50 eligible photos. The rotation option is independent.
3. Review the counts and use **Remi-Gallery.cmd** to try a new selfie search locally. Check several examples for lookalikes. To expand, confirm both consents and tick the reviewed-batch box before the next run. Reconfirm the outfit choice on resume or retry. Future runs with the option enabled skip unchanged photos already scanned for clothing, including photos with no person detected.
4. After review, publish with `uv run --locked python -m api.hosted --publish` and restart Render. This replaces the hosted index and clears active sessions on restart. Deployment alone cannot populate outfits.

The PC stores appearance vectors, clothing colour histograms, person boxes, capture times when supplied and hashed folder IDs in the private local SQLite file. Each person adds 1,536 vector bytes plus metadata. No body crops are stored. Turning off the option skips new clothing work and retains previous scans. Removing a photo from the album and running a complete listing clears its local records. Republish and restart to update the hosted copy.

## Rotated photos

New photos get four detection passes at quarter turns. This uses more CPU. Unchanged photos still skip by default. To recover missed faces, enable **Also check older photos for rotated faces (once)** and confirm consent. For more than 50 photos, also tick **I reviewed the test batch. Include all remaining photos this time** after reviewing the sample. Click **Index new photos**. Successful rechecks replace prior detections and skip on later runs. Failed rechecks retain prior matches.

Review the results locally. To replace the hosted snapshot, run `uv run --locked python -m api.hosted --publish` and restart Render. Drive originals stay unchanged.

## First run

The organizer runs on the trusted Windows account that owns this checkout and [Drive credentials](DRIVE.md). Keep other users out of this Windows account. The desktop tool has no network listener. Starting the website, receiving uploads and opening the organizer never start a scan.

On a fresh checkout run init.ps1, then run these commands from the root.

    uv run --locked python -m api.models
    uv run --locked python -m scripts.check_models
    uv run --locked python -m scripts.check_organizer

The model installer fetches pinned files from OpenCV Zoo and checks both SHA-256 values. The checks use generated images and an isolated temporary database.

1. Double-click Remi-Organizer.cmd. Confirm consent for everyone in the photos, including new uploads. If consent is missing, exclude those images from the source before indexing.
2. Choose a download mode and click **Index new photos** once. The first run attempts up to 50 new or changed images. Original files stay on Drive. The program uses two OpenCV threads and records each successful result, including zero faces.
3. **Pause** takes effect between photos after the current operation finishes. Closing while busy requests a pause. Reopen and explicitly click **Resume** to recheck membership and finish only the saved batch. New uploads wait for another start.
4. **Retry + finish batch** retries failed items and completes any pending items from the same saved batch. It skips successes, new uploads and changed or removed files. Resume alone only finishes pending items. HEIC uses pillow-heif and RAW DNG uses LibRaw via rawpy. Close and reopen the organizer after an update.
5. Check the displayed errors, elapsed time, average process CPU share, sampled peak working set and photos per minute. Run the following read-only validation. It checks SQLite integrity, normalized box ranges and vector lengths and norms. It cannot judge recognition accuracy.

       uv run --locked python -m scripts.check_index

6. Review the small batch before expanding. The next run defaults to 50 again. The optional full-run checkbox includes all remaining items for one click. A failure is eligible on a future new run, after untried photos. Drive files with no checksum or over 40 MiB, unsupported formats, invalid images or images exceeding 60 megapixels can fail.

## Speed and resume

Choose **Eco (1)** for one transfer at a time, **Balanced (2)** for two concurrent reads by default or **Turbo (4)** for four. Higher concurrency uses more bandwidth and RAM. If Drive is limiting requests or memory use is high, switch to a lower setting. The time estimate appears after five completed attempts and includes scan time.

**Adaptive (4–20)** starts at 12 downloads when memory allows. The number beside the time estimate is the current limit. Remi measures completed attempts per second over 40 photos at a time. It tries a higher limit, reverses direction when throughput drops and favors fewer connections when the rate levels off. File sizes and other network activity can affect the estimate.

Adaptive halves the limit on Drive retry or network error signals, down to four. Below 4 GiB of available RAM it caps the limit at eight, and below 2 GiB it caps it at four. Reads already in progress finish before the lower limit takes full effect. Choose Eco or Balanced to reduce memory and bandwidth use further. Each launch defaults to Balanced, so reselect Adaptive before resuming.

To change modes during a run, click **Pause** and wait for the active reads to settle. Close the old organizer after **Resume** appears if you updated the code. Reopen Remi-Organizer.cmd, select the speed, confirm consent and click **Resume**. The full-run checkbox is unnecessary on resume. Downloads waiting for processing may be fetched again. Completed unchanged photos stay indexed. Only the saved batch resumes, even when it contains more than 50 photos.

## Persistent thumbnails

The organizer makes a small JPEG from each successfully indexed photo using the same decoded frame. This also works when no faces are detected. Thumbnails are private, unencrypted copies in `data/thumbnails.sqlite3`, separate from the face index and encrypted Turso snapshots. Keep the directory outside shared or synced storage.

To fill missing thumbnails for an existing local collection, run the following from the repository root.

    uv run --locked python -m scripts.cache_thumbnails

This reads the index and checks the current Drive listing. It skips existing revisions, uses Drive thumbnails where available and decodes originals in memory if needed. It never runs face matching or modifies the face index. Use `--limit 12` to try a small sample. A repeat run picks up missing previews.

To remove all cached images, stop the gallery, organizer and any cache builder, then delete only `data/thumbnails.sqlite3`. Run the command again to rebuild it. Also remove this database when retiring the trip. Drive removals can take time to propagate to an open gallery. Close the gallery immediately if access must end now.

## Storage and removal

Local SQLite at data/remi.sqlite3 contains sensitive unencrypted embeddings, file identifiers and checksums. Keep the PC protected and the directory outside shared or synced folders. No original photo is stored. Remove a photo from the source and manually run a complete metadata scan to invalidate its records. Replaced and removed records are invalidated before new processing. Failed or incomplete listings do not reconcile the index. Never distribute the index. Retire the local index and any hosted copies when the trip service ends.

## Optional Turso Free snapshot

Use a dedicated [Turso](https://app.turso.tech/) libSQL database, one publisher and no paid overages. Set TURSO_DATABASE_URL (libsql://…turso.io) and a database-specific write token TURSO_AUTH_TOKEN in .env.local. Never use a public frontend variable. The first command below only checks connectivity. The second is an explicit publication of private data and requires consent covering hosted storage.

    uv run --locked python -m api.hosted
    uv run --locked python -m api.hosted --publish

Publication creates secrets/index.key on first use. Keep a secure backup separate from the database. Losing the key makes the snapshot unreadable. The publisher encrypts the full SQLite snapshot with AES-256-GCM, uploads chunks using the [libSQL HTTP API](https://docs.turso.tech/sdk/http/quickstart), verifies a round trip and then changes the active generation. Interrupted uploads can leave inactive encrypted chunks until the next successful publication. Every publish transfers a full snapshot, so check plan usage. There is no automatic synchronization. A hosted snapshot remains stale until republished. For a complete wipe remove the dedicated hosted database and local copies in accordance with provider retention. Hosted search and friend reference deletion are separate future work.
