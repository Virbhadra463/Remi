"""Drive v3 reader. Only fetch media discovered in a successful root scan."""

import hashlib
import io
from collections import deque
from collections.abc import Generator
from dataclasses import dataclass
from threading import Event
from typing import Annotated

import requests
from PIL import Image
from pydantic import BaseModel, Field, ValidationError
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

FILES = "https://www.googleapis.com/drive/v3/files"
FOLDER = "application/vnd.google-apps.folder"
MAX_BYTES = 40 * 1024 * 1024
VIDEO_EXTENSIONS = {
    ".mov",
    ".mp4",
    ".m4v",
    ".lrf",
    ".avi",
    ".mkv",
    ".webm",
    ".3gp",
    ".mts",
    ".m2ts",
    ".mpg",
    ".mpeg",
    ".wmv",
    ".mxf",
    ".insv",
}
DriveID = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]+$")]


class DriveError(Exception):
    """Only use constant, non-sensitive codes."""


class Capture(BaseModel):
    time: str | None = None


class VideoMetadata(BaseModel):
    durationMillis: int | None = Field(default=None, ge=0)


class Item(BaseModel):
    folder_path: tuple[tuple[str, str], ...] = Field(default=(), exclude=True)
    createdTime: str | None = None
    videoMediaMetadata: VideoMetadata | None = None
    resourceKey: str | None = None
    name: str | None = None
    imageMediaMetadata: Capture | None = None
    id: DriveID
    mimeType: str
    trashed: bool = False
    parents: list[DriveID] = Field(default_factory=list)
    thumbnailLink: str | None = None
    md5Checksum: str | None = None
    size: int | None = Field(default=None, ge=0)

    def is_video(self) -> bool:
        return self.mimeType.startswith("video/") or (
            self.mimeType
            in {"application/octet-stream", "application/mp4", "application/x-matroska"}
            and "." + (self.name or "").lower().split(".")[-1] in VIDEO_EXTENSIONS
        )


class Page(BaseModel):
    files: list[Item]
    nextPageToken: str | None = None
    incompleteSearch: bool = False


@dataclass(frozen=True)
class Inventory:
    folders: int
    pages: int
    photos: tuple[Item, ...]
    videos: tuple[Item, ...] = ()


class Drive:
    def __init__(self, session: requests.Session, root: str):
        self.session = session
        self.root = root
        self.retry_signal: Event | None = None
        self._photos: dict[str, Item] = {}
        retry = Retry(
            total=3,
            backoff_factor=0.5,
            allowed_methods={"GET"},
            status_forcelist=(429, 500, 502, 503, 504),
            raise_on_status=False,
        )
        session.mount(FILES, HTTPAdapter(max_retries=retry))

    def _get(self, path: str, params: dict[str, str]) -> requests.Response:
        try:
            response = self.session.get(
                FILES + path,
                params=params,
                timeout=(10, 45),
                stream=True,
                allow_redirects=False,
            )
        except requests.RequestException:
            raise DriveError("network_error") from None
        if self.retry_signal is not None and getattr(
            getattr(response.raw, "retries", None), "history", False
        ):
            self.retry_signal.set()
        if response.status_code != 200:
            response.close()
            code = {
                401: "authentication_failed",
                403: "access_denied",
                404: "missing_or_inaccessible",
                429: "rate_limited",
            }.get(response.status_code, "drive_request_failed")
            raise DriveError(code)
        return response

    def scan(self, *, thumbnails: bool = False, videos: bool = False) -> Inventory:
        self._photos.clear()
        try:
            return self._scan(thumbnails, videos)
        except (ValidationError, ValueError, requests.RequestException):
            raise DriveError("invalid_drive_response") from None

    def _scan(self, thumbnails: bool, videos: bool) -> Inventory:
        with self._get("/" + self.root, {"fields": "id,mimeType,trashed"}) as response:
            root = Item.model_validate(response.json())
        if root.id != self.root or root.trashed or root.mimeType != FOLDER:
            raise DriveError("invalid_folder")
        queue = deque([root.id])
        folders: dict[str, tuple[tuple[str, str], ...]] = {root.id: ()}
        photos: dict[str, Item] = {}
        clips: dict[str, Item] = {}
        pages = 0
        extra = ",thumbnailLink" if thumbnails else ""
        media = (
            "name,createdTime,resourceKey,videoMediaMetadata(durationMillis)"
            if videos
            else "name,createdTime,imageMediaMetadata(time)"
        )
        while queue:
            parent = queue.popleft()
            params = {
                "q": f"'{parent}' in parents and trashed = false",
                "fields": f"nextPageToken,incompleteSearch,files(id,mimeType,trashed,md5Checksum,size,{media}{extra})",
                "pageSize": "1000",
                "spaces": "drive",
            }
            tokens: set[str] = set()
            while True:
                with self._get("", params) as response:
                    page = Page.model_validate(response.json())
                pages += 1
                if page.incompleteSearch:
                    raise DriveError("incomplete_search")
                for item in page.files:
                    if item.trashed:
                        continue
                    if item.mimeType == FOLDER and item.id not in folders:
                        folders[item.id] = (
                            *folders[parent],
                            (item.id, item.name or "Unnamed folder"),
                        )
                        queue.append(item.id)
                    elif videos and item.is_video():
                        item.folder_path = folders[parent]
                        clips[item.id] = item
                    elif not videos and item.mimeType.startswith("image/"):
                        item.folder_path = folders[parent]
                        photos[item.id] = item
                token = page.nextPageToken
                if not token:
                    break
                if token in tokens:
                    raise DriveError("repeated_page_token")
                tokens.add(token)
                params["pageToken"] = token
        self._photos = photos
        return Inventory(
            len(folders), pages, tuple(photos.values()), tuple(clips.values())
        )

    def indexed_photo(self, file_id: str, checksum: str) -> str | None:
        return self.authorize_photo(file_id, checksum).thumbnailLink

    def release_photo(self, file_id: str) -> None:
        """Drop temporary media authorization before reusing a gallery session."""
        self._photos.pop(file_id, None)

    def authorize_photo(self, file_id: str, checksum: str) -> Item:
        photo = self._authorize(file_id, checksum, video=False)
        self._photos[file_id] = photo
        return photo

    def authorize_video(self, file_id: str, checksum: str) -> Item:
        return self._authorize(file_id, checksum, video=True)

    def stream_video(self, file_id: str, checksum: str) -> Generator[bytes]:
        item = self.authorize_video(file_id, checksum)
        digest = hashlib.md5(usedforsecurity=False)
        count = 0
        pending = b""
        with self._get("/" + item.id, {"alt": "media"}) as response:
            for chunk in response.iter_content(256 * 1024):
                count += len(chunk)
                if item.size is not None and count > item.size:
                    raise DriveError("size_mismatch")
                digest.update(chunk)
                if pending:
                    yield pending
                pending = chunk
        if (
            item.size is not None and count != item.size
        ) or digest.hexdigest() != checksum:
            raise DriveError("content_changed")

        if pending:
            yield pending

    def _authorize(self, file_id: str, checksum: str, *, video: bool) -> Item:
        """Authorize an indexed file against its live ancestry and revision."""

        def metadata(key: str) -> Item:
            with self._get(
                "/" + key,
                {
                    "fields": "id,name,mimeType,trashed,parents,md5Checksum,size,thumbnailLink"
                },
            ) as response:
                item = Item.model_validate(response.json())
            if item.id != key or item.trashed:
                raise DriveError("unavailable")
            return item

        photo = metadata(file_id)
        if (
            not (photo.is_video() if video else photo.mimeType.startswith("image/"))
            or not checksum
            or photo.md5Checksum != checksum
        ):
            raise DriveError("content_changed")
        seen = {file_id}
        node = photo
        while node.id != self.root:
            if len(node.parents) != 1 or node.parents[0] in seen or len(seen) > 100:
                raise DriveError("outside_folder")
            node = metadata(node.parents[0])
            if node.mimeType != FOLDER:
                raise DriveError("outside_folder")
            seen.add(node.id)
        return photo

    def read_photo(self, file_id: str, *, transport: "Drive | None" = None) -> bytes:
        # Parallel transfers share only the completed inventory, never a session.
        reader = transport or self
        if reader.root != self.root:
            raise DriveError("outside_scan")
        photo = self._photos.get(file_id)
        if photo is None:
            raise DriveError("outside_scan")
        if (photo.size or 0) > MAX_BYTES:
            raise DriveError("image_too_large")
        data = bytearray()
        try:
            with reader._get("/" + photo.id, {"alt": "media"}) as response:
                for chunk in response.iter_content(65536):
                    if len(data) + len(chunk) > MAX_BYTES:
                        raise DriveError("image_too_large")
                    if photo.size is not None and len(data) + len(chunk) > photo.size:
                        raise DriveError("size_mismatch")
                    data.extend(chunk)
        except requests.RequestException:
            raise DriveError("download_failed") from None
        if photo.size is not None and len(data) != photo.size:
            raise DriveError("size_mismatch")
        if (
            photo.md5Checksum
            and hashlib.md5(data, usedforsecurity=False).hexdigest()
            != photo.md5Checksum
        ):
            raise DriveError("content_changed")
        return bytes(data)


def check_one(drive: Drive) -> dict[str, int]:
    inventory = drive.scan()
    sample = next(
        (
            p
            for p in inventory.photos
            if p.mimeType in {"image/jpeg", "image/png", "image/webp"}
            and (p.size or 0) <= MAX_BYTES
        ),
        None,
    )
    if sample is None:
        raise DriveError("no_supported_sample")
    data = drive.read_photo(sample.id)
    try:
        with Image.open(io.BytesIO(data)) as image:
            image.verify()
    except (OSError, SyntaxError, ValueError, Image.DecompressionBombError):
        raise DriveError("invalid_image") from None
    return {
        "folders": inventory.folders,
        "pages": inventory.pages,
        "images": len(inventory.photos),
        "verified": 1,
    }
