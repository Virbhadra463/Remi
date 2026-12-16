"""One synchronous, explicitly requested run. No automatic start or resume."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from threading import Event
from time import monotonic, process_time
from typing import Protocol

from api.drive import DriveError, Inventory
from api.index_store import (
    Face,
    IndexStateError,
    fail,
    pending,
    plan,
    retryable,
    save,
    writer,
)


class Source(Protocol):
    def scan(self) -> Inventory: ...
    def read_photo(self, file_id: str) -> bytes: ...


class Extractor(Protocol):
    version: str

    def extract(self, data: bytes) -> Sequence[Face]: ...


class ImageError(Exception):
    """An individual image could not be decoded or processed."""


@dataclass
class Progress:
    state: str = "idle"
    total: int = 0
    skipped: int = 0
    scheduled: int = 0
    indexed: int = 0
    failed: int = 0
    faces: int = 0
    last_error: str = ""
    seconds: float = 0
    cpu_seconds: float = 0


def run(
    path: Path,
    source: Source,
    engine: Extractor,
    *,
    consent: bool,
    resume: bool = False,
    retry: bool = False,
    limit: int | None = 50,
    pause: Event | None = None,
    report: Callable[[Progress], None] | None = None,
) -> Progress:
    if not consent:
        raise IndexStateError("consent_required")
    if limit is not None and limit < 1:
        raise IndexStateError("invalid_limit")
    start, cpu = monotonic(), process_time()
    stats = Progress()

    def emit(state: str) -> None:
        stats.state = state
        stats.seconds = monotonic() - start
        stats.cpu_seconds = process_time() - cpu
        if report:
            report(replace(stats))

    with writer(path) as db:
        if retry and not retryable(db):
            raise IndexStateError("nothing_to_retry")
        if not retry and bool(pending(db)) != resume:
            raise IndexStateError(
                "resume_required" if not resume else "nothing_to_resume"
            )
        emit("scanning")
        items = source.scan().photos
        stats.total = len(items)
        keys, stats.skipped = plan(db, items, engine.version, limit, resume, retry)
        checksums = {item.id: item.md5Checksum for item in items}
        stats.scheduled = len(keys)
        emit("processing")
        for key in keys:
            if pause and pause.is_set():
                emit("paused")
                return stats
            try:
                if not checksums[key]:
                    raise DriveError("checksum_missing")
                faces = engine.extract(source.read_photo(key))
            except (DriveError, ImageError) as exc:
                stats.last_error = str(exc) or "invalid_image"
                fail(db, key, stats.last_error)
                stats.failed += 1
            else:
                save(db, key, faces)
                stats.indexed += 1
                stats.faces += len(faces)
            emit("processing")
        emit("finished")
        return stats
