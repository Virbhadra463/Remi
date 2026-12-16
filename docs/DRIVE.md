# Connect the organizer's Drive

Run these steps once on the organizer's computer. Remi uses a dedicated Google service account with [Drive read-only scope](https://developers.google.com/workspace/drive/api/guides/api-specific-auth). The scope permits reading everything visible to that identity, so share only the trip folder with it.

1. Select or create a project in [Google Cloud](https://console.cloud.google.com/) and [enable Google Drive API](https://console.cloud.google.com/apis/library/drive.googleapis.com). No paid resource is required for this setup.
2. In [IAM & Admin → Service Accounts](https://console.cloud.google.com/iam-admin/serviceaccounts), create a dedicated account such as remi-reader. Leave optional project roles empty. Copy its email.
3. In Google Drive, open Share on the trip folder. Add that email as Viewer. Keep general access unchanged. The account needs permission to download originals.
4. In the service account's Keys tab, choose Add key → Create new key → JSON. Keep the file private. Save it as secrets/drive.json in this checkout or point GOOGLE_APPLICATION_CREDENTIALS at a private path outside Git. Never paste the key into chat or put it in public/, app/ or NEXT_PUBLIC variables. Follow [Google key handling guidance](https://cloud.google.com/iam/docs/best-practices-for-managing-service-account-keys). Revoke unused keys.
5. In .env.local set GOOGLE_DRIVE_FOLDER_ID to just the ID from the folder URL. This is already configured on the original PC. The process environment takes priority.

From the project root run:

    uv run --locked python -m api.check_drive

The command scans metadata recursively via [files.list](https://developers.google.com/workspace/drive/api/reference/rest/v3/files/list). It follows page tokens, ignores shortcuts and trashed items and counts unique image IDs. It [downloads](https://developers.google.com/workspace/drive/api/guides/manage-downloads) one JPEG, PNG or WebP up to 40 MiB, checks size and checksum when supplied, and uses Pillow to verify the image in memory. It prints only aggregate counts. A zero exit with verified equal to 1 is required for live acceptance. It performs no face detection, indexing or writes to Drive.

## Troubleshooting

- credentials_missing or credentials_invalid — check path and service account JSON format. Do not use an OAuth client file.
- access_denied or missing_or_inaccessible — check API enablement, folder ID, Viewer sharing, inherited permissions and download restrictions.
- authentication_failed or drive_check_failed — check key status, clock and connectivity. Never log the raw provider exception.
- incomplete_search, repeated_page_token or drive_request_failed — retry the command from the start. Discard partial listings.
- no_supported_sample — confirm at least one accessible JPEG, PNG or WebP within the limit.
- content_changed or size_mismatch — repeat the scan after uploads finish.

Automated tests use in-memory HTTP fixtures. Record the real check separately in the tracker without IDs or filenames. No scheduled scans or public Drive routes are enabled.
