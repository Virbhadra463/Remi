"""Stream originals from the authorized local album without staging a ZIP on disk."""

import re
from collections import deque
from collections.abc import Generator, Iterator
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from pathlib import PurePath
from threading import BoundedSemaphore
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
        # Coalesce tiny ZIP records and bound each network write.
        parts, self.parts = self.parts, []
        if len(parts) > 8:
            # The central directory contains thousands of small records.
            parts = [b"".join(parts)]
        for part in parts:
            for offset in range(0, len(part), 256 * 1024):
                yield part[offset : offset + 256 * 1024]


# Share a small transfer budget across all archives in this process. Keep a
# permit until the consumer drains the file, even when the network stalls.
ZIP_WINDOW = 4
PREFETCH_BYTES = 8 * 1024 * 1024
_workers = ThreadPoolExecutor(max_workers=ZIP_WINDOW, thread_name_prefix="zip")
_capacity = BoundedSemaphore(ZIP_WINDOW)
# Include slow consumers in the memory budget for non-prefetched bytes.
_foreground = BoundedSemaphore(2)
Prepared = tuple[str, bytes | None]


class Reader:
    """One reusable authenticated session, never accessed by two jobs at once."""

    def __init__(self) -> None:
        self.drive: Drive | None = None

    def prepare(self, row: Row) -> Prepared:
        if self.drive is None:
            self.drive = connect()
        item = self.drive.authorize_photo(*row)
        data = None
        if item.size is not None and item.size <= PREFETCH_BYTES:
            data = self.drive.read_photo(row[0])
        return item.name or "photo", data

    def close(self) -> None:
        if self.drive:
            self.drive.session.close()

    def discard(self, task: Future[Prepared]) -> None:
        try:
            self.close()
        finally:
            _capacity.release()


def ordered_photos(rows: list[Row]) -> Generator[tuple[str, bytes] | None]:
    pending: deque[tuple[Reader, Future[Prepared]]] = deque()
    idle: list[Reader] = []
    cursor = 0
    try:
        for row in rows:
            while (
                cursor < len(rows)
                and len(pending) < ZIP_WINDOW
                and _capacity.acquire(False)
            ):
                reader = idle.pop() if idle else Reader()
                try:
                    pending.append(
                        (reader, _workers.submit(reader.prepare, rows[cursor]))
                    )
                except BaseException:
                    _capacity.release()
                    reader.close()
                    raise
                cursor += 1
            if pending:
                reader, task = pending.popleft()
            else:
                # Other archives hold the lookahead slots. Make forward
                # progress through the normal full-resolution path.
                reader = idle.pop() if idle else Reader()
                task = None
                cursor += 1
            foreground = False
            try:
                try:
                    if task is None:
                        _foreground.acquire()
                        foreground = True
                        with slots:
                            name, data = reader.prepare(row)
                    else:
                        name, data = task.result()
                    if data is None:
                        # Large or unknown sizes are fetched only on their turn.
                        if not foreground:
                            _foreground.acquire()
                            foreground = True
                        assert reader.drive is not None
                        with slots:
                            data = reader.drive.read_photo(row[0])
                except FAILURES:
                    yield None
                else:
                    yield name, data
                    del data
            finally:
                if foreground:
                    _foreground.release()
                if reader.drive:
                    reader.drive.release_photo(row[0])
                idle.append(reader)
                if task is not None:
                    del task
                    _capacity.release()
    finally:
        for reader, job in pending:
            job.add_done_callback(reader.discard)
            job.cancel()
        for reader in idle:
            reader.close()


def archive(rows: list[Row]) -> Generator[bytes]:
    sink = Sink()
    used: set[str] = set()
    missing: list[str] = []
    with ZipFile(sink, "w") as out, closing(ordered_photos(rows)) as stream:
        for number in range(1, len(rows) + 1):
            result = next(stream)
            if result is None:
                missing.append(str(number))
                continue
            name, data = result
            out.writestr(filename(name, used), data)
            del result, data
            yield from sink.drain()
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
