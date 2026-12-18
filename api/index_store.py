"""SQLite state for the organizer's current batch and completed photos."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from datetime import datetime
from hashlib import sha256
from pathlib import Path

from api.drive import Item


@dataclass(frozen=True)
class Face:
    # Normalized coordinates in the EXIF-oriented image.
    box: tuple[float, float, float, float]
    score: float
    vector: bytes


OUTFIT_VERSION = "yolox-osnet-lab-v1"


@dataclass(frozen=True)
class Clothing:
    box: tuple[float, float, float, float]
    turns: int
    vector: bytes


def context(item: Item) -> tuple[int | None, str]:
    stamp = item.imageMediaMetadata.time if item.imageMediaMetadata else None
    seconds = None
    if stamp:
        try:
            seconds = int(
                (
                    datetime.strptime(stamp, "%Y:%m:%d %H:%M:%S") - datetime(1970, 1, 1)
                ).total_seconds()
            )
        except ValueError:
            pass
    folder = (
        sha256(item.folder_path[-1][0].encode()).hexdigest() if item.folder_path else ""
    )
    return seconds, folder


def outfit_batch(db: sqlite3.Connection) -> bool:
    return bool(db.execute("SELECT 1 FROM outfit_batch").fetchone())


class IndexStateError(Exception):
    """Stable messages suitable for the operator."""


@contextmanager
def writer(path: Path) -> Iterator[sqlite3.Connection]:
    path.parent.mkdir(parents=True, exist_ok=True)
    # Hold a separate SQLite lock across network calls, never a data transaction.
    # A process exit releases this lock even after an unclean shutdown.
    with closing(sqlite3.connect(str(path) + ".lock", timeout=0)) as lock:
        try:
            lock.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError:
            raise IndexStateError("already_running") from None
        with closing(sqlite3.connect(path)) as db:
            db.executescript("""
                PRAGMA foreign_keys = ON;
                PRAGMA secure_delete = ON;
                CREATE TABLE IF NOT EXISTS photos(
                    id TEXT PRIMARY KEY, checksum TEXT NOT NULL, model TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS faces(
                    photo TEXT REFERENCES photos(id) ON DELETE CASCADE,
                    x1 REAL, y1 REAL, x2 REAL, y2 REAL, score REAL, vector BLOB NOT NULL);
                CREATE INDEX IF NOT EXISTS photo_faces ON faces(photo);
                CREATE TABLE IF NOT EXISTS rotation_checked(
                    id TEXT PRIMARY KEY REFERENCES photos(id) ON DELETE CASCADE);
                CREATE TABLE IF NOT EXISTS outfit_batch(enabled INTEGER PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS outfit_scans(
                    id TEXT PRIMARY KEY REFERENCES photos(id) ON DELETE CASCADE,
                    version TEXT, captured INTEGER, folder TEXT);
                CREATE TABLE IF NOT EXISTS outfits(
                    photo TEXT REFERENCES outfit_scans(id) ON DELETE CASCADE,
                    x1 REAL,y1 REAL,x2 REAL,y2 REAL,turns INTEGER,vector BLOB NOT NULL);
                CREATE INDEX IF NOT EXISTS photo_outfits ON outfits(photo);
                CREATE TABLE IF NOT EXISTS failures(id TEXT PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS batch(
                    id TEXT PRIMARY KEY, checksum TEXT NOT NULL, model TEXT NOT NULL,
                    outcome TEXT);
                """)
            yield db


def pending(db: sqlite3.Connection) -> int:
    return int(
        db.execute("SELECT count(*) FROM batch WHERE outcome IS NULL").fetchone()[0]
    )


def retryable(db: sqlite3.Connection) -> int:
    return int(
        db.execute(
            "SELECT count(*) FROM batch WHERE outcome NOT IN ('ok','deferred')"
        ).fetchone()[0]
    )


def plan(
    db: sqlite3.Connection,
    items: Sequence[Item],
    model: str,
    limit: int | None,
    resume: bool,
    retry: bool = False,
    revisit: bool = False,
    outfits: bool = False,
) -> tuple[list[str], int]:
    current = {p.id: p.md5Checksum for p in items}
    with db:
        if resume or retry:
            if outfits != outfit_batch(db):
                raise IndexStateError("match_saved_outfit_consent")
        else:
            db.execute("DELETE FROM outfit_batch")
            if outfits:
                db.execute("INSERT INTO outfit_batch VALUES(?)", (int(revisit),))
        scanned = {
            row[0]
            for row in db.execute(
                "SELECT id FROM outfit_scans WHERE version=?", (OUTFIT_VERSION,)
            )
        }
        if outfits:
            db.executemany(
                "UPDATE outfit_scans SET captured=?,folder=? WHERE id=?",
                ((*context(i), i.id) for i in items if i.id in scanned),
            )
        # Only call after a complete listing. Invalidate removed or replaced
        # content even if its replacement later fails or is outside this batch.
        done = set()
        checked = (
            {r[0] for r in db.execute("SELECT id FROM rotation_checked")}
            if revisit
            else set()
        )
        for key, checksum, version in db.execute(
            "SELECT id,checksum,model FROM photos"
        ).fetchall():
            if current.get(key) == checksum and model == version:
                if (not revisit or key in checked) and (not outfits or key in scanned):
                    done.add(key)
            else:
                db.execute("DELETE FROM photos WHERE id=?", (key,))
        if retry:
            db.execute(
                "UPDATE batch SET outcome=NULL WHERE outcome NOT IN ('ok','deferred')"
            )
        if resume or retry:
            for key, checksum, version in db.execute(
                "SELECT id,checksum,model FROM batch WHERE outcome IS NULL"
            ).fetchall():
                if current.get(key) != checksum or version != model:
                    db.execute("UPDATE batch SET outcome='deferred' WHERE id=?", (key,))
        else:
            db.execute("DELETE FROM batch")
            # Retry failures on later manual starts, behind previously untried items.
            todo = [key for key in current if key not in done]
            failed = {r[0] for r in db.execute("SELECT id FROM failures")}
            todo.sort(key=lambda key: key in failed)
            db.executemany(
                "INSERT INTO batch VALUES(?,?,?,NULL)",
                ((key, current[key] or "", model) for key in todo[:limit]),
            )
    return [
        row[0]
        for row in db.execute(
            "SELECT id FROM batch WHERE outcome IS NULL ORDER BY rowid"
        )
    ], len(done)


def save(
    db: sqlite3.Connection,
    key: str,
    faces: Sequence[Face] | None,
    *,
    rotated: bool = False,
    clothing: Sequence[Clothing] | None = None,
    item: Item | None = None,
) -> None:
    with db:
        if faces is not None:
            db.execute("DELETE FROM faces WHERE photo=?", (key,))
            db.execute(
                "INSERT OR IGNORE INTO photos SELECT id,checksum,model FROM batch WHERE id=? AND outcome IS NULL",
                (key,),
            )
            db.executemany(
                "INSERT INTO faces VALUES(?,?,?,?,?,?,?)",
                ((key, *f.box, f.score, f.vector) for f in faces),
            )
            if rotated:
                db.execute("INSERT OR IGNORE INTO rotation_checked VALUES(?)", (key,))
        if clothing is not None:
            if item is None or item.id != key or not outfit_batch(db):
                raise IndexStateError("outfit_consent_required")
            db.execute("DELETE FROM outfit_scans WHERE id=?", (key,))
            db.execute(
                "INSERT INTO outfit_scans VALUES(?,?,?,?)",
                (key, OUTFIT_VERSION, *context(item)),
            )
            db.executemany(
                "INSERT INTO outfits VALUES(?,?,?,?,?,?,?)",
                ((key, *c.box, c.turns, c.vector) for c in clothing),
            )
        db.execute("DELETE FROM failures WHERE id=?", (key,))
        db.execute("UPDATE batch SET outcome='ok' WHERE id=?", (key,))


def fail(db: sqlite3.Connection, key: str, code: str) -> None:
    with db:
        db.execute("INSERT OR IGNORE INTO failures VALUES(?)", (key,))
        db.execute("UPDATE batch SET outcome=? WHERE id=?", (code, key))
