"""Build missing previews for already indexed originals without running recognition."""

import argparse
import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
from io import BytesIO
from threading import BoundedSemaphore, local
from time import time

import requests
from google.auth.exceptions import GoogleAuthError
from PIL import Image

from api.check_drive import ROOT, connect, drive_config
from api.drive import DriveError, Item
from api.gallery import render, small_preview
from api.indexing import ImageError
from api.thumbnail_store import Store, encode, identity, scope


def main(limit: int | None) -> int:
    index = ROOT / "data" / "remi.sqlite3"
    with closing(sqlite3.connect(index.as_uri() + "?mode=ro", uri=True)) as db:
        indexed = dict(db.execute("SELECT id,checksum FROM photos"))
    store = Store(index)
    store.initialize()
    root, path = drive_config()
    account = scope(root, path)
    started = time()
    drive = connect()
    with drive.session:
        inventory = drive.scan(thumbnails=True)
    store.validate(root, account, inventory, started)
    existing = store.existing()
    eligible = [
        item
        for item in inventory.photos
        if item.md5Checksum and indexed.get(item.id) == item.md5Checksum
    ]
    pending = [
        item
        for item in eligible
        if identity(root, item.id, indexed[item.id]) not in existing
    ][:limit]
    print(
        json.dumps(
            {
                "indexed": len(indexed),
                "eligible": len(eligible),
                "pending": len(pending),
            }
        ),
        flush=True,
    )
    workers = local()
    heavy = BoundedSemaphore(3)
    with ExitStack() as sessions:

        def build(item: Item) -> bool:
            try:
                if not hasattr(workers, "media"):
                    workers.media = sessions.enter_context(requests.Session())
                data = (
                    small_preview(item.thumbnailLink, workers.media)
                    if item.thumbnailLink
                    else None
                )
                if data:
                    with Image.open(BytesIO(data)) as img:
                        jpeg = encode(img)
                else:
                    with heavy:
                        if not hasattr(workers, "drive"):
                            workers.drive = connect()
                            sessions.enter_context(workers.drive.session)
                        client = workers.drive
                        client.indexed_photo(item.id, indexed[item.id])
                        jpeg = render(client, item.id, False)
                        client.release_photo(item.id)
                store.put(identity(root, item.id, indexed[item.id]), jpeg)
                return True
            except (
                DriveError,
                GoogleAuthError,
                OSError,
                ValueError,
                ImageError,
                sqlite3.Error,
                SyntaxError,
            ):
                return False

        failed = 0
        with ThreadPoolExecutor(max_workers=12) as pool:
            for n, ok in enumerate(pool.map(build, pending), 1):
                failed += not ok
                if n % 250 == 0:
                    print(json.dumps({"processed": n, "failed": failed}), flush=True)
    print(
        json.dumps(
            {
                "saved": len(pending) - failed,
                "failed": failed,
                "seconds": round(time() - started, 1),
            }
        ),
        flush=True,
    )
    return int(failed > 0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("limit must be positive")
    try:
        raise SystemExit(main(args.limit))
    except (DriveError, GoogleAuthError, OSError, ValueError, sqlite3.Error):
        raise SystemExit(
            "Thumbnail preparation failed. Check the local index, disk space and Drive access."
        ) from None
