"""Session-scoped Drive video gallery. No indexing or transcoding."""

from collections.abc import Generator, Iterator
from contextlib import closing
from threading import Lock
from urllib.parse import quote
from zipfile import ZipFile

from fastapi import APIRouter, HTTPException, Response
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from api.check_drive import connect
from api.downloads import FAILURES, HEADERS, Selection, Sink, filename
from api.drive import Item
from api.gallery import (
    MediaInfo,
    borrow,
    media_info,
    opaque_key,
    require_album,
    small_preview,
    thumb_slots,
    thumbnails,
)
from api.search_routes import Owner

router = APIRouter(prefix="/api/videos")
_inventory: tuple[Item, ...] = ()
_scan = Lock()


class Clip(BaseModel):
    drive_url: str
    info: MediaInfo
    key: str
    name: str
    size: int | None
    duration: int | None
    mime: str


def catalog(user: bytes) -> dict[str, Item]:
    require_album(user)
    return {opaque_key(user, f"video:{v.id}:{v.md5Checksum}"): v for v in _inventory}


@router.get("")
def listing(user: Owner, response: Response) -> list[Clip]:
    global _inventory
    require_album(user)
    response.headers.update(HEADERS)
    try:
        with _scan:
            drive = connect()
            with drive.session:
                _inventory = drive.scan(videos=True).videos
    except FAILURES:
        raise HTTPException(502, "videos_unavailable") from None
    return [
        Clip(
            drive_url=f"https://drive.google.com/file/d/{v.id}/view"
            + (f"?resourcekey={quote(v.resourceKey, safe='')}" if v.resourceKey else ""),
            info=media_info(user, v),
            key=k,
            name=filename(v.name or "video", set()),
            size=v.size,
            duration=v.videoMediaMetadata.durationMillis
            if v.videoMediaMetadata
            else None,
            mime={
                "video/mp4": "video/mp4",
                "video/quicktime": "video/quicktime",
                "video/webm": "video/webm",
            }.get(v.mimeType, "video/mp4"),
        )
        for k, v in catalog(user).items()
    ]


@router.get("/{key}")
def poster(key: str, user: Owner) -> Response:
    item = catalog(user).get(key)
    if not item:
        raise HTTPException(404, "not_indexed")
    try:
        with thumb_slots, borrow(item.id, connect) as client:
            url = client.drive.authorize_video(
                item.id, item.md5Checksum or ""
            ).thumbnailLink
            cache_key = (
                client.drive.root,
                f"video:{item.id}",
                item.md5Checksum or "",
            )
            data = thumbnails.get(cache_key)
            if data is None and url:
                data = small_preview(url, client.media)
                if data:
                    thumbnails.put(cache_key, data)
            if data:
                mime = (
                    "image/png"
                    if data.startswith(b"\x89PNG")
                    else "image/webp"
                    if data.startswith(b"RIFF")
                    else "image/jpeg"
                )
                return Response(data, headers=HEADERS, media_type=mime)
    except FAILURES:
        pass
    raise HTTPException(502, "preview_unavailable")


def video_archive(items: list[Item]) -> Iterator[bytes]:
    sink = Sink()
    used: set[str] = set()
    missing: list[str] = []
    drive = connect()
    with drive.session, ZipFile(sink, "w") as archive:
        for i, item in enumerate(items, 1):
            with closing(drive.stream_video(item.id, item.md5Checksum or "")) as chunks:
                try:
                    first = next(chunks, b"")
                except FAILURES:
                    missing.append(str(i))
                    continue
                name = filename(item.name or "video", used)
                # Abort on mid-file failure. A partial entry must never look complete.
                with archive.open(name, "w", force_zip64=True) as entry:
                    entry.write(first)
                    yield from sink.drain()
                    for chunk in chunks:
                        entry.write(chunk)
                        yield from sink.drain()
                yield from sink.drain()
        if missing:
            archive.writestr(
                "Unavailable.txt", "Unavailable positions: " + ", ".join(missing)
            )
        archive.comment = f"Remi missing={len(missing)}".encode()
    yield from sink.drain()


def single(item: Item) -> Generator[bytes]:
    drive = connect()
    with drive.session:
        yield from drive.stream_video(item.id, item.md5Checksum or "")


@router.post("/download")
def download(selection: Selection, user: Owner) -> Response:
    lookup = catalog(user)
    keys = selection.keys
    if len(keys) != len(set(keys)) or (not selection.archive and len(keys) != 1):
        raise HTTPException(422, "invalid_selection")
    if any(k not in lookup for k in keys):
        raise HTTPException(404, "not_indexed")
    items = [lookup[k] for k in keys]
    if selection.archive:
        return StreamingResponse(
            video_archive(items),
            media_type="application/zip",
            headers={
                **HEADERS,
                "Content-Disposition": 'attachment; filename="Remi.zip"',
            },
        )
    item = items[0]
    data = single(item)
    try:
        first = next(data, b"")
    except FAILURES:
        raise HTTPException(502, "original_unavailable") from None

    def body() -> Iterator[bytes]:
        with closing(data):
            yield first
            yield from data

    name = filename(item.name or "video", set())
    return StreamingResponse(
        body(),
        media_type="application/octet-stream",
        headers={
            **HEADERS,
            "Content-Disposition": "attachment; filename*=UTF-8''"
            + quote(name, safe=""),
        },
    )
