"""Private, indexed-only preview gallery for the local organizer."""

import hashlib
import hmac
import os
import sqlite3
from collections import OrderedDict
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from queue import Empty, LifoQueue
from threading import BoundedSemaphore, Lock
from urllib.parse import urlsplit

import requests
from fastapi import APIRouter, HTTPException, Response
from google.auth.exceptions import GoogleAuthError
from PIL import Image

from api.check_drive import connect, drive_config
from api.decoding import decode
from api.drive import Drive, DriveError
from api.indexing import ImageError
from api.search_routes import Owner, service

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
    config: tuple[str, Path, int, int]
    drive: Drive
    media: requests.Session

    def close(self) -> None:
        self.drive.session.close()
        self.media.close()


clients: LifoQueue[PreviewClient] = LifoQueue(THUMB_WORKERS)
thumbnails = Thumbnails()


@contextmanager
def borrow(file_id: str) -> Iterator[PreviewClient]:
    root, path = drive_config()
    stat = path.stat()
    config = (root, path, stat.st_mtime_ns, stat.st_size)
    try:
        client = clients.get_nowait()
    except Empty:
        client = None
    if client is None or client.config != config:
        if client:
            client.close()
        client = PreviewClient(config, connect(), requests.Session())
    try:
        yield client
    except BaseException:
        client.close()
        raise
    else:
        client.drive.release_photo(file_id)
        client.media.cookies.clear()
        clients.put_nowait(client)


def catalog(user: bytes) -> dict[str, tuple[str, str]]:
    key = os.getenv("REMI_ORGANIZER_KEY", "")
    if not key or not hmac.compare_digest(hashlib.sha256(key.encode()).digest(), user):
        raise HTTPException(403, "organizer_only")
    if not service.path.exists():
        return {}
    try:
        with closing(
            sqlite3.connect(service.path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            return {
                hmac.digest(user, k.encode(), "sha256").hex(): (k, c)
                for k, c in db.execute("SELECT id,checksum FROM photos ORDER BY rowid")
            }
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
    with thumb_slots, borrow(file_id) as client:
        # Recheck access, ancestry and revision even when we already have the pixels.
        url = client.drive.indexed_photo(file_id, checksum)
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
    return list(catalog(user))


@router.get("/{key}")
def photo(
    key: str, user: Owner, large: bool = False, prefetch: bool = False
) -> Response:
    row = catalog(user).get(key)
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
