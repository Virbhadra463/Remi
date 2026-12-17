# Remi hosted release

The hosted interface is separate from Remi-Gallery.cmd. The local launcher keeps its loopback key. Friends cannot run indexing. Each invited account has access to the entire indexed album, including downloads. Search references and feedback belong to one session. A friend can download and reshare an original.

## Open registration

Set `REMI_OPEN_REGISTRATION=true` on the Render API to allow every verified Google account to view and download the entire album. Anyone who knows or discovers the site can sign in. No signup roster is stored. This setting remains active until you turn it off.

To close registration, set the value to `false` in Render Environment and deploy. This replaces the running process, ends sessions and restores the existing REMI_EMAILS list. Suspending Render instead leaves the setting unchanged for the next startup. Neither operation changes Google Drive link sharing.

## Before inviting anyone

1. Google Drive sharing is independent of Remi. Anyone with the original folder link can access a link-shared folder, including recipients of forwarded links. For named-only access, add the service account and uploaders individually before choosing Restricted. Check separately shared child items too.
2. In [Google Auth Platform](https://console.cloud.google.com/auth/clients) create a Web application client. Set the authorized JavaScript origin to the exact production HTTPS origin, without a path. Use the public client ID only. Configure the Google consent screen and test users if applicable. Invite-only mode requires Gmail or Google Workspace identities.
3. Vercel needs only REMI_API, the HTTPS Render origin. No private credentials belong there. Render uses api.cloud:create with Uvicorn, --factory, one worker and --no-access-log. Build with uv sync --locked --no-dev and uv run --locked --no-dev python -m api.models. The API serves only a locked health response when required settings are missing.
4. In Render Environment set REMI_WEB_ORIGIN, GOOGLE_CLIENT_ID and REMI_EMAILS (comma-separated). Set GOOGLE_DRIVE_FOLDER_ID, REMI_DRIVE_JSON (base64 service account JSON), TURSO_DATABASE_URL, TURSO_AUTH_TOKEN and REMI_INDEX_KEY (base64 of the original 32-byte index key). Base64 is reversible. Keep secrets out of logs, Git, screenshots and chat. Use a dedicated database and service account shared only on the intended folder. Save and deploy. Removing an email and restarting revokes sessions.
5. Check that anonymous API calls are denied. A verified account outside the invitation list should enter only during open registration. Exercise consent, selfie, review, preview, original, ZIP, deletion and logout. Verify old links do not work in another session. Repeat after Render sleeps and after redeploy.

## Updates

Index manually on the organizer PC. Run `uv run --locked python -m api.hosted --publish` to replace the encrypted snapshot deliberately. Back up secrets/index.key privately before replacing your PC. Restart the Render service to load the latest copy. Code updates on Render are manual. Vercel builds the linked main branch. Never upload the local working directory, configuration or preview database as a deployment bundle.

The browser holds a one-hour session token in memory. Reloading requires a new sign-in. Signing in again replaces the previous session for that address. Sign out or delete your face reference before leaving. Closing a tab alone leaves server memory until expiration or restart. Downloads already saved are outside Remi's control. Free service sleep can interrupt activity. Monitor shared workspace quotas and avoid paid upgrades.
