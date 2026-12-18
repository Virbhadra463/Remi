"""Private, indexed-only preview gallery for the local organizer."""

import hashlib
import hmac
import os
import sqlite3
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from queue import Empty, LifoQueue
from threading import BoundedSemaphore, Lock, Thread
from time import monotonic, time
from urllib.parse import urlsplit

import requests
from fastapi import APIRouter, HTTPException, Response
from google.auth.exceptions import GoogleAuthError
from PIL import Image
from pydantic import BaseModel

from api.check_drive import connect, drive_config
from api.decoding import decode
from api.drive import Drive, DriveError, Item
from api.friends import FriendKey
from api.indexing import ImageError
from api.search_routes import Owner, service
from api.thumbnail_store import Store, identity, scope

router = APIRouter(prefix="/api/photos")
slots = BoundedSemaphore(3)
THUMB_WORKERS = 6
thumb_slots = BoundedSemaphore(THUMB_WORKERS)
CacheKey = tuple[str, str, str]


class Thumbnails:
    def __init__(self, budget: int = 32 * 1024**2) -> None:
        self.budget = budget
        self.size = 0
        self.items: OrderedDict[CacheKey, bytes] = OrderedDict()
        self.lock = Lock()

    def get(self, key: CacheKey) -> bytes | None:
        with self.lock:
            data = self.items.get(key)
            if data is not None:
                self.items.move_to_end(key)
            return data

    def put(self, key: CacheKey, data: bytes) -> None:
        if len(data) > self.budget:
            return
        with self.lock:
            self.size -= len(self.items.pop(key, b""))
            self.items[key] = data
            self.size += len(data)
            while self.size > self.budget:
                self.size -= len(self.items.popitem(last=False)[1])


@dataclass
class PreviewClient:
    config: tuple[object, ...]
    drive: Drive
    media: requests.Session

    def close(self) -> None:
        self.drive.session.close()
        self.media.close()


clients: LifoQueue[PreviewClient] = LifoQueue(THUMB_WORKERS)
thumbnails = Thumbnails()


class AccessRefresh:
    """Coalesce gallery activity into one background metadata validation."""

    def __init__(self) -> None:
        self.lock = Lock()
        self.next_check = 0.0

    def request(self, store: Store) -> None:
        if not store.path.is_file() or not self.lock.acquire(blocking=False):
            return
        if monotonic() < self.next_check:
            self.lock.release()
            return
        Thread(target=self.refresh, args=(store,), daemon=True).start()

    def refresh(self, store: Store) -> None:
        try:
            started = time()
            root, path = drive_config()
            account = scope(root, path)
            drive = connect()
            with drive.session:
                inventory = drive.scan()
            if drive.root != root:
                raise DriveError("configuration_changed")
            store.validate(root, account, inventory, started)
            self.next_check = monotonic() + 300
        except (OSError, ValueError, sqlite3.Error, GoogleAuthError, DriveError):
            # A failed listing must never extend the lifetime of previous grants.
            self.next_check = monotonic() + 30
        finally:
            self.lock.release()


refresh = AccessRefresh()


@lru_cache(maxsize=12000)
def opaque_key(user: bytes, file_id: str) -> str:
    return hmac.digest(user, file_id.encode(), "sha256").hex()


@contextmanager
def borrow(
    file_id: str, connector: Callable[[], Drive] | None = None
) -> Iterator[PreviewClient]:
    fn = connector or connect
    try:
        root, path = drive_config()
        stat = path.stat()
        config: tuple[object, ...] = (
            fn,
            root,
            path,
            stat.st_mtime_ns,
            stat.st_size,
        )
    except (OSError, ValueError):
        config = (fn,)
    try:
        client = clients.get_nowait()
    except Empty:
        client = None
    if client is None or client.config != config:
        if client:
            client.close()
        client = PreviewClient(config, fn(), requests.Session())
    try:
        yield client
    except BaseException:
        client.close()
        raise
    else:
        client.drive.release_photo(file_id)
        client.media.cookies.clear()
        clients.put_nowait(client)


_ids: dict[str, str] = {}


def require_album(user: bytes) -> None:
    key = os.getenv("REMI_ORGANIZER_KEY", "")
    if not isinstance(user, FriendKey) and (
        not key or not hmac.compare_digest(hashlib.sha256(key.encode()).digest(), user)
    ):
        raise HTTPException(403, "organizer_only")


def catalog(user: bytes, requested: str | None = None) -> dict[str, tuple[str, str]]:
    global _ids
    require_album(user)
    if not service.path.exists():
        return {}
    try:
        with closing(
            sqlite3.connect(service.path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            # The map is only a lookup hint. Recheck both ownership and the
            # current SQLite revision for each tile, even after reindexing.
            if requested is not None:
                known = _ids.get(requested)
                if known and opaque_key(user, known) == requested:
                    row = db.execute(
                        "SELECT id,checksum FROM photos WHERE id=?", (known,)
                    ).fetchone()
                    return {requested: row} if row else {}
            rows = {
                opaque_key(user, k): (k, c)
                for k, c in db.execute("SELECT id,checksum FROM photos ORDER BY rowid")
            }
            _ids = {token: row[0] for token, row in rows.items()}
            return rows
    except sqlite3.Error:
        raise HTTPException(503, "index_unavailable") from None


def small_preview(url: str, media: requests.Session) -> bytes | None:
    # Drive's time-limited thumbnail URL stays server-side. Never send credentials.
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(
        ".googleusercontent.com"
    ):
        return None
    try:
        with media.get(url, timeout=(4, 10), stream=True, allow_redirects=False) as res:
            if res.status_code == 200 and res.headers.get(
                "Content-Type", ""
            ).startswith("image/"):
                data = res.raw.read(2_000_001)
                if len(data) <= 2_000_000:
                    with Image.open(BytesIO(data)) as image:
                        if (
                            image.format in {"JPEG", "PNG", "WEBP"}
                            and max(image.size) <= 2048
                        ):
                            image.verify()
                            return data
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        pass
    return None


def render(drive: Drive, file_id: str, large: bool) -> bytes:
    rgb = decode(drive.read_photo(file_id))[:, :, ::-1]
    image = Image.fromarray(rgb)
    if not large:
        image.thumbnail((480, 480))
    out = BytesIO()
    image.save(out, "JPEG", quality=88)
    return out.getvalue()


def preview(
    file_id: str, checksum: str, large: bool, *, prefetch: bool = False
) -> bytes:
    if large:
        drive = connect()
        with drive.session:
            drive.indexed_photo(file_id, checksum)
            return render(drive, file_id, True)
    store = Store(service.path)
    if store.path.is_file():
        refresh.request(store)
        root, path = drive_config()
        try:
            disk = store.get(identity(root, file_id, checksum), scope(root, path))
            if disk:
                return disk
        except sqlite3.Error:
            pass
    with thumb_slots, borrow(file_id) as client:
        # New, expired or unavailable validation requires direct authorization.
        url = client.drive.indexed_photo(file_id, checksum)
        if store.path.is_file():
            try:
                disk = store.get(
                    identity(client.drive.root, file_id, checksum), b"", live=True
                )
                if disk:
                    return disk
            except sqlite3.Error:
                pass
        key = (client.drive.root, file_id, checksum)
        cached = thumbnails.get(key)
        if cached is not None:
            return cached
        data = small_preview(url, client.media) if url else None
        if not data and prefetch:
            return b""
        if not data:
            with slots:
                data = render(client.drive, file_id, False)
        thumbnails.put(key, data)
        return data


@router.get("")
def photos(user: Owner, response: Response) -> list[str]:
    response.headers["Cache-Control"] = "private, no-store"
    keys = list(catalog(user))
    if keys:
        refresh.request(Store(service.path))
    return keys


class MediaInfo(BaseModel):
    size: int | None = None
    folders: list[tuple[str, str]]
    date: str | None


def media_info(user: bytes, item: Item) -> MediaInfo:
    taken = item.imageMediaMetadata.time if item.imageMediaMetadata else None
    date = item.createdTime
    if taken:
        try:
            date = datetime.strptime(taken, "%Y:%m:%d %H:%M:%S").isoformat()
        except ValueError:
            pass
    return MediaInfo(
        size=item.size,
        folders=[
            (opaque_key(user, "folder:" + key), name) for key, name in item.folder_path
        ],
        date=date,
    )


@router.get("/details")
def details(user: Owner, response: Response) -> dict[str, MediaInfo]:
    response.headers["Cache-Control"] = "private, no-store"
    indexed = catalog(user)
    if not indexed:
        return {}
    try:
        drive = connect()
        with drive.session:
            photos = drive.scan().photos
    except (DriveError, OSError, ValueError, GoogleAuthError):
        raise HTTPException(502, "details_unavailable") from None
    return {
        key: media_info(user, item)
        for item in photos
        if indexed.get(key := opaque_key(user, item.id)) == (item.id, item.md5Checksum)
    }


@router.get("/{key}")
def photo(
    key: str, user: Owner, large: bool = False, prefetch: bool = False
) -> Response:
    row = catalog(user, key).get(key)
    if not row:
        raise HTTPException(404, "not_indexed")
    try:
        if prefetch:
            content = preview(*row, False, prefetch=True)
            if not content:
                return Response(
                    status_code=204, headers={"Cache-Control": "private, no-store"}
                )
        elif large:
            with slots:
                content = preview(*row, True)
        else:
            content = preview(*row, False)
        with Image.open(BytesIO(content)) as image:
            mime = Image.MIME[image.format or "JPEG"]
    except (DriveError, ImageError, GoogleAuthError, OSError, ValueError):
        raise HTTPException(502, "preview_unavailable") from None
    return Response(
        content,
        media_type=mime,
        headers={
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
