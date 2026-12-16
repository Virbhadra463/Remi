# Remi

The name comes from reminiscence. Remi helps friends rediscover shared trips. The organizer created and owns the shared Drive folder.

A private hosted web app for friends to find themselves among 7,000–10,000 photos in a shared Google Drive folder. The organizer operates the index. Friends use a phone or computer to search and download originals.

## Acceptance by journey

- **Setup (F00)** A fresh checkout installs locked dependencies and verifies a live page and API without Drive secrets.
- **Connect (F01)** The organizer grants read-only access. Descend through every subfolder and page, deduplicate IDs, retrieve an actual image and surface access errors without leaking credentials.
- **Index (F02)** Establish consent for people in the collection before processing. Start with a small real batch, inspect face boxes, counts and failures, then decide whether to expand. Friends can keep uploading. Only the organizer can click “Index new photos” to start a single scan, including nested folders. Uploads, timers and restarts never trigger indexing. Files missed by a scan wait for the next click. Paused or interrupted runs require an explicit “Resume” click. Persist metadata and vectors, resume safely, skip unchanged files and show progress, failures and totals. Provide a low-impact mode with pause and resume.
- **Find (F03–04)** An authorized friend consents and uploads a selfie or records a short video. Explain permission denial, no usable face and empty results. Return ranked photos in a responsive lazy gallery. A friend can delete their references and derived feedback.
- **Review (F05)** Ask “Is this you?” with the candidate face highlighted in group shots. Yes boosts similar faces, No demotes them, Skip leaves ranking alone. Keep uncertain masked or balaclava matches and nearby timestamps in a separate review group. No model retraining.
- **Save (F06)** Download a single original or select multiple or all results for a ZIP. Preserve bytes, resolve duplicate names and report unavailable files.
- **Release (F07)** Exercise access controls, consent, deletion, persistence and a full real journey over HTTPS before sharing. Keep development private until protection is verified.

## Design brief

Use a retro travel scrapbook with warm paper, mustard #D79922, cream #EFE2BA, vermilion #F13C20, royal blue #4056A1 and lavender #C5CBE3. Use organic travel drawings, whitespace and restrained motion. Consider Patrick Hand SC and Patrick Hand with readable controls. Avoid dashboard grids of cards, glass and gradients. Follow the supplied concept on a warm off-white canvas. Place a cream handwritten Remi wordmark on a diagonal blue corner. Set “Find your” in blue over “memories.” in vermilion with a playful, heavy handwritten face. Place the cream “Upload your selfie” label on a blue button below. On the right, layer a blue peak with a cream snowcap, a lavender foothill and a mustard sun over a winding dashed trail. Stack the illustration below the action on phones. The black frame and palette strip are presentation aids only.

## Limits

Personal use only. No local photo prototype, paid AI, clothing recognition, Redis, Celery, Supabase, microservices or vector database. Clothing recognition requires separate approval.
