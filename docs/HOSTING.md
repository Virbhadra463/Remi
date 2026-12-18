# Remi hosted release

The hosted interface is separate from Remi-Gallery.cmd. The local launcher keeps its loopback key. Friends cannot run indexing. Each invited account has access to the entire indexed album, including downloads. Search references and feedback belong to one session. A friend can download and reshare an original.

## Open registration

Set `REMI_OPEN_REGISTRATION=true` on the Render API to allow every verified Google account to view and download the entire album. Anyone who knows or discovers the site can sign in. No signup roster is stored. This setting remains active until you turn it off.

To close registration, set the value to `false` in Render Environment and deploy. This replaces the running process and restores the combined invitation lists. Startup removes saved grants outside the invitation list. Suspending Render instead leaves the setting unchanged for the next startup. Neither operation changes Google Drive link sharing.

## Before inviting anyone

Keep the original `REMI_EMAILS` list. To add friends without overwriting it, use the next unused numbered variable such as `REMI_EMAILS_1` or `REMI_EMAILS_2` in Render. Each accepts comma-separated Google addresses. Remi combines all lists at startup. Remove an address from every list and redeploy to revoke it.

1. Google Drive sharing is independent of Remi. Anyone with the original folder link can access a link-shared folder, including recipients of forwarded links. For named-only access, add the service account and uploaders individually before choosing Restricted. Check separately shared child items too.
2. In [Google Auth Platform](https://console.cloud.google.com/auth/clients) create a Web application client. Set the authorized JavaScript origin to the exact production HTTPS origin, without a path. Use the public client ID only. Configure the Google consent screen and test users if applicable. Invite-only mode requires Gmail or Google Workspace identities.
3. Vercel needs only REMI_API, the HTTPS Render origin. No private credentials belong there. Render uses api.cloud:create with Uvicorn, --factory, one worker and --no-access-log. Build with uv sync --locked --no-dev and uv run --locked --no-dev python -m api.models. The API serves only a locked health response when required settings are missing.
4. In Render Environment set REMI_WEB_ORIGIN, GOOGLE_CLIENT_ID and REMI_EMAILS (comma-separated). Set GOOGLE_DRIVE_FOLDER_ID, REMI_DRIVE_JSON (base64 service account JSON), TURSO_DATABASE_URL, TURSO_AUTH_TOKEN and REMI_INDEX_KEY (base64 of the original 32-byte index key). Base64 is reversible. Keep secrets out of logs, Git, screenshots and chat. Use a dedicated database and service account shared only on the intended folder. Save and deploy. Removing an email and restarting revokes sessions.
5. Check that anonymous API calls are denied. A verified account outside the invitation list should enter only during open registration. Exercise consent, selfie, review, preview, original, ZIP, deletion and logout. Verify old links do not work in another session. Repeat after Render sleeps and after redeploy.

## Updates

Index manually on the organizer PC. Run `uv run --locked python -m api.hosted --publish` to replace the encrypted snapshot deliberately. Back up secrets/index.key privately before replacing your PC. Restart the Render service to load the latest copy. Code updates on Render are manual. Vercel builds the linked main branch. Never upload the local working directory, configuration or preview database as a deployment bundle.

## Trusted browsers

Google sign-in automatically remembers this browser for 30 days. Upload a selfie once and agree to face matching. Returning to this browser restores the signed-in account and shows **View my matches**. Remi discards the original selfie. The saved reference and optional outfit preference expire 30 days from sign-in. Feedback and confirmations stay in session memory. Anyone using that browser profile can access the album during this period.

**Delete my face reference** clears the saved reference and feedback while keeping you signed in. **Sign out** revokes the device and clears its reference. A fresh Google sign-in replaces any prior device for that account. Closing the tab or clearing cookies alone does not delete server data. Expired records are inaccessible and removed on startup or hourly while running. Saved downloads remain on your device.

On shared devices, sign out before leaving. Render needs write access to the dedicated Turso database for trusted browsers. This requires no additional credentials on Vercel. Test with `uv run --locked python -m scripts.check_invitation` after a production build.
