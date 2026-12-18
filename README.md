# Remi

**Find your memories.** Remi helps you find the photos you’re in across a shared Google Drive trip folder. Start with a selfie or a frame from a short video, review the suggested faces, then save your favorite shots in their original quality.

**Current release · Windows organizer and hosted preview.** Keep the local launcher URL private. See [hosted setup](docs/HOSTING.md) for Google invitations, snapshot recovery and release checks. Hosted friend access still needs live verification.

## Open an existing album

1. Double-click [Remi-Gallery.cmd](Remi-Gallery.cmd). Keep the launcher window open while you use the gallery.
2. Choose **All photos** to browse, or **Upload your selfie** or **Record a short video** to search. For video, choose one frame and confirm consent before matching.
3. Open **Matches** and check the highlighted face. **Yes** and **No** refine the ranking. **Skip** keeps the order. If you reject one face in a group photo, Remi can suggest someone else in the same shot.
4. Choose **Download original** in the viewer, or tick several photos and choose **Download selected · ZIP**. **Download all** includes the entire current view, even suggestions you haven’t reviewed.

After confirming a face, try **Find nearby photos**. It looks for shots taken within 90 seconds of a confirmed photo. This can turn up a photo where you’re facing away from the camera. Check those suggestions yourself since capture time alone can’t confirm who’s pictured.

Use **Delete my face reference** to clear your current search and feedback. Closing the browser tab alone leaves the session running. Press **Ctrl+C** in the launcher to stop the local servers.

## Set up a new Windows PC

Install Git, Node.js 22.19 with npm 10, and [uv](https://docs.astral.sh/uv/). The project uses uv to manage Python 3.12. Choose a private folder outside any shared or synced directory.

### 1. Install and verify

Run these commands in PowerShell for a fresh checkout. If you already have the repository, start in its root and run only the initialization command.

```powershell
git clone https://github.com/Virbhadra463/Remi.git
Set-Location Remi
powershell -NoProfile -ExecutionPolicy Bypass -File .\init.ps1
```

Initialization installs locked dependencies, runs the checks and builds the gallery. It needs no Drive credentials and starts no indexing job.

### 2. Connect Google Drive

Follow the [Drive setup guide](docs/DRIVE.md) to enable the Drive API and create a dedicated service account. Share only the trip folder with that account as a **Viewer** with permission to download originals. Keep the folder’s general access unchanged.

Save the private service account key as `secrets/drive.json`. Create `.env.local` from the template if needed.

```powershell
if (!(Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

Set `GOOGLE_DRIVE_FOLDER_ID` to the folder ID from the Drive URL. If you stored the key elsewhere, set `GOOGLE_APPLICATION_CREDENTIALS` to its path. The following check scans folder metadata and verifies one sample image in memory. Look for `"verified": 1` in the output.

```powershell
uv run --locked python -m api.check_drive
```

### 3. Prepare face matching

Download the pinned OpenCV YuNet and SFace models, then run the synthetic inference check.

```powershell
uv run --locked python -m api.models
uv run --locked python -m scripts.check_models
```

### 4. Index the first photos

Double-click [Remi-Organizer.cmd](Remi-Organizer.cmd). Confirm that everyone pictured has agreed to face indexing, including anyone in new uploads. Exclude photos without consent before starting.

Click **Index new photos**. The first batch processes up to 50 photos. Open the gallery and check a few group shots and suggested matches. After reviewing the sample, select **Include all remaining photos this time** for the next run.

## Keep the album up to date

Indexing is manual. Uploads, app launches and restarts never trigger a scan. When friends add photos, click **Index new photos** again. Remi scans nested folders, skips unchanged files and updates the index for changed or removed photos. Refresh the gallery afterward.

| Download mode | Concurrent reads | When to use it |
| --- | ---: | --- |
| Eco | 1 | Keep network and memory use low |
| Balanced | 2 | Default for everyday use |
| Turbo | 4 | Use a fixed higher limit |
| Adaptive | 4–20 | Let Remi adjust to throughput, available RAM and Drive retries |

Adaptive starts at 12 when memory allows. These settings control Drive downloads. Face detection and matching run locally on the CPU.

| If you see… | What to do |
| --- | --- |
| **Resume** and a disabled full-batch checkbox | The saved batch already has its scope. Confirm consent and click **Resume** to continue it. |
| Failed photos | Check Drive access and file formats, then use **Retry + finish batch**. Successful photos stay indexed. |
| An expired gallery session | Reopen `Remi-Gallery.cmd` to start a fresh private session. |
| Missing photos in a ZIP | Check `Unavailable.txt` inside the archive for the affected positions. |

See the [indexing guide](docs/INDEXING.md) for pause behavior, supported formats, size limits and integrity checks.

## Where the data lives

| Data | Location |
| --- | --- |
| Original photos | Google Drive. Remi reads them on demand. Downloads you choose to save create local copies and may include location metadata. |
| Small gallery previews | `data/thumbnails.sqlite3` on the organizer’s PC. This **unencrypted** cache survives restarts. See [thumbnail access and removal](docs/INDEXING.md#persistent-thumbnails). |
| Face embeddings, face boxes, file IDs, checksums and batch progress | `data/remi.sqlite3` on the organizer’s PC. This local database is **unencrypted**. |
| Search reference and feedback | Hosted sign-in [remembers this browser](docs/HOSTING.md#trusted-browsers) for 30 days and saves the encrypted face reference after selfie consent. Feedback stays in memory. |
| Optional encrypted snapshot | Turso, only after explicit manual publication with consent for hosted storage. There is no automatic sync. |

Keep the index, credentials, encryption keys and personal photos out of Git. Treat face matches as suggestions and review them before sharing. Google Drive sharing works independently of Remi.

## Development

The Next.js and React gallery talks to a local FastAPI backend. FastAPI handles Drive access, OpenCV inference and SQLite. The gallery launcher creates a temporary authenticated session on loopback ports.

| Task | Command from the repository root |
| --- | --- |
| Run lint, type checks, tests, production build and HTTP smoke checks | `.\make.cmd check` on Windows or `make check` on Unix |
| Initialize a Unix development checkout | `sh init.sh` |
| Test organizer controls with a temporary database | `uv run --locked python -m scripts.check_organizer` |
| Test the built gallery with Chrome and simulated camera input | `uv run --locked python -m scripts.check_gallery` |
| Check an existing local index without modifying it | `uv run --locked python -m scripts.check_index` |

Read the [gallery guide](docs/GALLERY.md), [architecture](docs/ARCHITECTURE.md) and [product requirements](docs/PRODUCT.md) for details. [Progress](PROGRESS.md), [decisions](DECISIONS.md) and the [feature tracker](feature_list.json) record what has been verified and what remains open.
