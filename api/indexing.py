"""One synchronous, explicitly requested run. No automatic start or resume."""

from collections import deque
from collections.abc import Callable, Generator, Sequence
from concurrent.futures import Future, ThreadPoolExecutor
from contextlib import closing
from dataclasses import dataclass, replace
from functools import partial
from pathlib import Path
from threading import Event
from time import monotonic, process_time
from typing import Protocol

from api.adaptive import MAX_READERS, Adaptive
from api.drive import DriveError, Inventory
from api.index_store import (
    Clothing,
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


Reader = Callable[[str], bytes]


def downloads(
    keys: list[str],
    readers: Sequence[Reader],
    pause: Event,
    adaptive: Adaptive | None = None,
) -> Generator[tuple[str, Callable[[], bytes]], None, None]:
    """At most one outstanding transfer per session. Consume in batch order."""
    if len(readers) == 1:
        for key in keys:
            if pause.is_set():
                break
            yield key, partial(readers[0], key)
        return
    with ThreadPoolExecutor(max_workers=len(readers)) as pool:
        available = deque(readers)
        inflight: deque[tuple[str, Reader, Future[bytes]]] = deque()
        cursor = 0
        while (cursor < len(keys) or inflight) and not pause.is_set():
            target = adaptive.limit if adaptive else len(readers)
            # When the limit drops, drain outstanding reads without replacing them.
            while available and len(inflight) < target and cursor < len(keys):
                if pause.is_set():
                    return
                reader = available.popleft()
                key = keys[cursor]
                inflight.append((key, reader, pool.submit(reader, key)))
                cursor += 1
            key, reader, transfer = inflight.popleft()
            yield key, transfer.result
            del transfer
            available.appendleft(reader)


@dataclass
class Progress:
    state: str = "idle"
    total: int = 0
    skipped: int = 0
    scheduled: int = 0
    indexed: int = 0
    failed: int = 0
    outfits: int = 0
    faces: int = 0
    last_error: str = ""
    seconds: float = 0
    cpu_seconds: float = 0
    target: int = 0


def run(
    path: Path,
    source: Source,
    engine: Extractor,
    *,
    consent: bool,
    outfit_consent: bool = False,
    clothing: Callable[[bytes], Sequence[Clothing]] | None = None,
    resume: bool = False,
    retry: bool = False,
    revisit: bool = False,
    limit: int | None = 50,
    pause: Event | None = None,
    report: Callable[[Progress], None] | None = None,
    extra_readers: Sequence[Reader] = (),
    adaptive: bool = False,
    retry_signal: Event | None = None,
    on_saved: Callable[[str, str], None] | None = None,
) -> Progress:
    if clothing is not None and not outfit_consent:
        raise IndexStateError("outfit_consent_required")
    if not consent:
        raise IndexStateError("consent_required")
    if len(extra_readers) > (MAX_READERS - 1 if adaptive else 3):
        raise IndexStateError("too_many_readers")
    if adaptive and len(extra_readers) != MAX_READERS - 1:
        raise IndexStateError("adaptive_readers_required")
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
        keys, stats.skipped = plan(
            db,
            items,
            engine.version,
            limit,
            resume,
            retry,
            revisit,
            clothing is not None,
        )
        metadata = {i.id: i for i in items}
        keep_faces = (
            {r[0] for r in db.execute("SELECT id FROM photos")} if clothing else set()
        )
        # A paused outfit-only backfill must preserve old face rows on resume.
        if clothing and (resume or retry):
            revisit = bool(db.execute("SELECT enabled FROM outfit_batch").fetchone()[0])
        if revisit:
            keep_faces.intersection_update(
                r[0] for r in db.execute("SELECT id FROM rotation_checked")
            )
        checksums = {item.id: item.md5Checksum for item in items}
        stats.scheduled = len(keys)
        tuning = Adaptive(retry_signal) if adaptive else None
        if tuning:
            stats.target = tuning.limit
        emit("processing")
        stop = pause or Event()
        readers = (source.read_photo, *extra_readers)

        def checked(read: Reader, key: str) -> bytes:
            if not checksums[key]:
                raise DriveError("checksum_missing")
            try:
                return read(key)
            except DriveError as exc:
                if tuning and str(exc) in {
                    "rate_limited",
                    "network_error",
                    "drive_request_failed",
                    "download_failed",
                    "access_denied",
                    "authentication_failed",
                }:
                    tuning.trouble.set()
                raise

        with closing(
            downloads(keys, [partial(checked, r) for r in readers], stop, tuning)
        ) as stream:
            for key, receive in stream:
                try:
                    data = receive()
                    del receive
                    if stop.is_set():
                        break
                    try:
                        faces = None if key in keep_faces else engine.extract(data)
                        people = clothing(data) if clothing else None
                    finally:
                        del data
                except (DriveError, ImageError) as exc:
                    stats.last_error = str(exc) or "invalid_image"
                    fail(db, key, stats.last_error)
                    stats.failed += 1
                else:
                    save(
                        db,
                        key,
                        faces,
                        rotated=getattr(engine, "rotations", False),
                        clothing=people,
                        item=metadata[key],
                    )
                    checksum = checksums[key]
                    if on_saved and checksum and faces is not None:
                        on_saved(key, checksum)
                    stats.indexed += 1
                    stats.faces += len(faces or ())
                    stats.outfits += len(people or ())
                if tuning:
                    tuning.observe()
                    stats.target = tuning.limit
                emit("processing")
        emit("paused" if stats.indexed + stats.failed < len(keys) else "finished")
        return stats
