# Remi gallery on Windows

Double-click **Remi-Gallery.cmd** from the project folder after initialization. Keep the launcher open. It starts FastAPI and Next.js on temporary loopback ports and opens the local album in your default browser. Use Ctrl+C in the launcher to stop. Reopen the launcher if the session expires. Do not share the startup URL.

- **All photos** lists indexed photos, including photos without detected faces. Click **Show more** once to enable continuous scrolling for photos, matches and videos. This browser remembers the preference across visits when local storage is available. Choose any photo to enlarge it. Use the previous and next controls or arrow keys. Escape closes the viewer.
- **Upload your selfie** accepts a photo up to 12 MiB or a playable local video up to 80 MiB. HEIC previews depend on browser support. The backend can decode HEIC even if the browser cannot preview it.
- **Record a short video** requests camera access after you start recording. Three seconds of silent video stay in the browser. Pause to select a frame. Only the selected frame is sent for local matching after consent.
- **Matches** contains ranked candidates. Choose **Delete my face reference** to remove the in-memory reference. Closing a tab alone does not clear server memory. Stopping the server does.
- The desktop selfie check is separate. Its discarded references cannot be restored. Choose a selfie again in the web gallery.

## Thumbnail loading

The private homepage preloads up to eight thumbnails. Scrolling loads nearby rows. The organizer saves small previews on this PC so the gallery can reuse them after a restart. See [persistent thumbnails](INDEXING.md#persistent-thumbnails) to fill or remove the cache.

While browsing, Remi refreshes Drive permissions and revisions in the background about every five minutes. A removed photo can still be served from a listing up to ten minutes old. After expiry, Remi checks Drive directly until the listing refreshes. Opening an album after a long break may therefore take longer. Browser preloads can be used once within 20 seconds. Photos already displayed stay visible until the page is closed or refreshed.

## Review matches

Start with a clear **Likely match**. One **Yes** moves similar likely photos to **Confirmed** with an **Auto** label. Check the count in the dialog and close it whenever you like. Guided review stops after three face confirmations, ten answers including skips, or when there are no more likely matches to suggest. The ten-answer counter resets on page reload or a new search.

Automatic matches can be wrong. Open an **Auto** photo and choose **No** to correct it. Corrections and **Undo** recalculate the group. The remaining suggestions are optional. Use **Select confirmed** followed by **Download selected** to save the group. Select it again after changing your answers to update the selection.

Opening a suggestion starts loading the enlarged photo and queues up to 12 more in the same review group. Remi shows the grid thumbnail while the larger image arrives. The face outline and **Yes** and **No** controls become available after decoding. You can **Skip** sooner. If a photo fails, use **Retry preview**.

Remi adjusts the queue after each answer. Three previews can load at once, so moving quickly on a slow connection can still leave a wait. Preloading uses Drive bandwidth even for photos you never open. Closing the dialog drops its in-memory previews and cancels outstanding browser requests.

Open a suggestion in **Matches** and check the highlighted face. **Yes** confirms it. **No** rejects that face, so another person in the same photo may appear for review. Both refine this search. **Skip** advances without changing rankings. Use **Undo** on the same screen to reverse the last answer.

After confirming a face, choose **Find nearby photos** to check for missed shots within 90 seconds. These suggestions have no face box. Check the whole photo, especially when camera clocks differ. A new selfie, deleting the reference or stopping the server clears feedback.

## Save originals

Open a photo in **Matches** or **All photos** and choose **Download original**. It keeps the original format and metadata, which may include location. Preview markings are excluded.

Tick the upper-left boxes and choose **Download selected · ZIP**. With no boxes checked, **Download all** includes the entire current view, even photos beyond **Show more**. In Matches this includes uncertain and nearby suggestions. Select specific shots if you only want confirmed ones.

When Drive reports all file sizes, Remi shows the estimated total before download and a percentage while saving. Remaining time is estimated from the transfer so far. Missing files, ZIP headers and changing network speeds can affect it. Keep the tab and launcher open until the download finishes. Browsers with a save picker can stream ZIPs directly to disk. Other browsers assemble the download first, so use smaller selections for large albums. Duplicate names receive numbered suffixes. If a photo changed, moved or could not be retrieved, check the missing count and **Unavailable.txt** in the ZIP for positions in the requested list.

## Boundaries

This is a single-organizer preview on a trusted PC. It is not a shared or deployed site. No hosted snapshot is published. Enlarged previews and downloads require live Drive permission and checksum checks. Google thumbnails may differ in framing from the larger preview. The gallery does not initiate indexing. After a manual indexing run, refresh the album to update the list.

## Verification

Run npm run verify to build and run the automated checks. After a successful build run uv run --locked python -m scripts.check_gallery for local Chrome tests with synthetic album responses and simulated camera input. Set REMI_BROWSER=msedge to use Edge. On a fresh checkout run init.ps1 and follow INDEXING.md for local model setup. Rebuild after editing web code.
## Videos

Open **Videos** to list clips in the trip folder and its subfolders. **Refresh** checks Drive again. Video discovery never runs face recognition or changes the photo index. The gallery labels DJI LRF preview files separately from MOV and MP4 recordings.

Click a video thumbnail to open the file in Google Drive in a new tab. Remi loads only the poster and metadata for browsing. Drive controls access and preview support. Files such as LRF may need a separate player. **Download original** works independently of playback. Select clips with the checkboxes and choose **Download selected** for a ZIP, or clear the selection and use **Download all** for every listed clip, including those behind Show more. Check the total size first.

Choose a browser with a file save picker for large downloads. Other browsers buffer the download before saving. Use smaller selections on phones or if a long transfer fails. The ZIP preserves video bytes and uses numbered suffixes for duplicate filenames. Files missing before transfer are listed in Unavailable.txt. If a transfer fails mid-file, retry the download.

## Folder and date controls

Choose a Drive folder to include its nested folders. Choose **All folders** to reset. The viewer, selection and ZIP downloads follow the visible list. **Newest first** and **Oldest first** use photo capture time when available and otherwise Drive creation time. Videos use Drive creation time. Missing dates appear last. Matches starts with **Best match**.

## Possible outfit matches

After the [organizer scan](INDEXING.md#optional-outfit-matching), choose **Include possible outfit matches** when submitting a selfie. Remi uses strong or confirmed face matches in trip photos as outfit examples. You can wear something else in the selfie. Open a suggestion to check the highlighted person. Similar clothing can be misleading. You can confirm, reject, skip or download without reviewing everything. An outfit suggestion never automatically confirms other photos. Delete your reference to clear the current search and its decisions. The shared album index remains with the organizer.
