"""Stream originals from the authorized local album without staging a ZIP on disk."""

import re
from collections.abc import Iterator
from pathlib import PurePath
from typing import Annotated
from urllib.parse import quote
from zipfile import ZipFile

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from google.auth.exceptions import GoogleAuthError
from pydantic import BaseModel, ConfigDict, Field

from api.check_drive import connect
from api.drive import VIDEO_EXTENSIONS, Drive, DriveError
from api.gallery import catalog, slots
from api.search_routes import Owner

router = APIRouter()
Key = Annotated[str, Field(pattern=r"^[a-f0-9]{64}$")]
Row = tuple[str, str]
FAILURES = (DriveError, GoogleAuthError, OSError, ValueError)
HEADERS = {"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"}


class Selection(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    keys: list[Key] = Field(min_length=1, max_length=10000)
    archive: bool


def filename(raw: str, used: set[str]) -> str:
    # Keep one portable path component, even for names supplied by other uploaders.
    name = re.sub(r'[\x00-\x1f\x7f<>:"/\\|?*\u202a-\u202e\u2066-\u2069]', "_", raw)
    name = name.strip(" .") or "photo"
    ext = PurePath(name).suffix
    if ext.lower() not in {
        *VIDEO_EXTENSIONS,
        ".jpg",
        ".jpeg",
        ".heic",
        ".heif",
        ".dng",
        ".png",
        ".webp",
        ".avif",
        ".tif",
        ".tiff",
        ".gif",
        ".bmp",
        ".jxl",
        ".cr2",
        ".nef",
        ".arw",
    }:
        ext = ".bin"
    stem = name.removesuffix(ext).encode()[:180].decode(errors="ignore")
    if re.match(r"^(con|prn|aux|nul|com[1-9]|lpt[1-9]) *(?:\.|$)", stem, re.IGNORECASE):
        stem = "_" + stem
    result = stem + ext
    n = 1
    while result.casefold() in used:
        n += 1
        result = f"{stem} ({n}){ext}"
    used.add(result.casefold())
    return result


def original(drive: Drive, row: Row, used: set[str]) -> tuple[str, bytes]:
    with slots:
        item = drive.authorize_photo(*row)
        data = drive.read_photo(item.id)
    return filename(item.name or "photo", used), data


class Sink:
    """Non-seekable output so zipfile tracks offsets across drained chunks."""

    def __init__(self) -> None:
        self.parts: list[bytes] = []

    def write(self, data: bytes) -> int:
        if data:
            self.parts.append(data)
        return len(data)

    def flush(self) -> None:
        pass

    def close(self) -> None:
        self.parts.clear()

    def drain(self) -> Iterator[bytes]:
        yield from self.parts
        self.parts.clear()


def archive(rows: list[Row]) -> Iterator[bytes]:
    sink = Sink()
    used: set[str] = set()
    missing: list[str] = []
    with ZipFile(sink, "w") as out:
        try:
            drive = connect()
            with drive.session:
                for number, row in enumerate(rows, 1):
                    try:
                        name, data = original(drive, row, used)
                    except FAILURES:
                        missing.append(str(number))
                        continue
                    out.writestr(name, data)
                    del data
                    yield from sink.drain()
        except FAILURES:
            missing = [str(i) for i in range(1, len(rows) + 1)]
        if missing:
            out.writestr(
                "Unavailable.txt",
                "Unavailable positions in your selection (starting at 1):\n"
                + ", ".join(missing),
            )
        out.comment = f"Remi missing={len(missing)}".encode()
    yield from sink.drain()


@router.post("/api/download")
def download(selection: Selection, user: Owner) -> Response:
    photos = catalog(user)
    keys = selection.keys
    if len(set(keys)) != len(keys) or (not selection.archive and len(keys) != 1):
        raise HTTPException(422, "invalid_selection")
    if any(k not in photos for k in keys):
        raise HTTPException(404, "not_indexed")
    rows = [photos[k] for k in keys]
    if selection.archive:
        return StreamingResponse(
            archive(rows),
            media_type="application/zip",
            headers={
                **HEADERS,
                "Content-Disposition": 'attachment; filename="Remi.zip"',
            },
        )
    try:
        drive = connect()
        with drive.session:
            name, data = original(drive, rows[0], set())
    except FAILURES:
        raise HTTPException(502, "original_unavailable") from None
    return Response(
        data,
        media_type="application/octet-stream",
        headers={
            **HEADERS,
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(name, safe=""),
        },
    )
