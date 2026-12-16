"""Private, indexed-only preview gallery for the local organizer."""

import hashlib
import hmac
import os
import sqlite3
from contextlib import closing
from io import BytesIO
from threading import BoundedSemaphore
from urllib.parse import urlsplit

import requests
from fastapi import APIRouter, HTTPException, Response
from google.auth.exceptions import GoogleAuthError
from PIL import Image

from api.check_drive import connect
from api.decoding import decode
from api.drive import DriveError
from api.indexing import ImageError
from api.search_routes import Owner, service

router = APIRouter(prefix="/api/photos")
slots = BoundedSemaphore(3)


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


def small_preview(url: str) -> bytes | None:
    # Drive's time-limited thumbnail URL stays server-side. Never send credentials.
    parsed = urlsplit(url)
    if parsed.scheme != "https" or not (parsed.hostname or "").endswith(
        ".googleusercontent.com"
    ):
        return None
    try:
        with requests.get(
            url, timeout=(4, 10), stream=True, allow_redirects=False
        ) as res:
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


def preview(file_id: str, checksum: str, large: bool) -> bytes:
    drive = connect()
    with drive.session:
        url = drive.indexed_photo(file_id, checksum)
        if url and not large:
            data = small_preview(url)
            if data:
                return data
        rgb = decode(drive.read_photo(file_id))[:, :, ::-1]
        image = Image.fromarray(rgb)
        if not large:
            image.thumbnail((480, 480))
        out = BytesIO()
        image.save(out, "JPEG", quality=88)
        return out.getvalue()


@router.get("")
def photos(user: Owner, response: Response) -> list[str]:
    response.headers["Cache-Control"] = "private, no-store"
    return list(catalog(user))


@router.get("/{key}")
def photo(key: str, user: Owner, large: bool = False) -> Response:
    row = catalog(user).get(key)
    if not row:
        raise HTTPException(404, "not_indexed")
    try:
        with slots:
            content = preview(*row, large)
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
