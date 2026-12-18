"""SQLite state for the organizer's current batch and completed photos."""

import sqlite3
from collections.abc import Iterator, Sequence
from contextlib import closing, contextmanager
from dataclasses import dataclass
from pathlib import Path

from api.drive import Item


@dataclass(frozen=True)
class Face:
    # Normalized coordinates in the EXIF-oriented image.
    box: tuple[float, float, float, float]
    score: float
    vector: bytes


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
) -> tuple[list[str], int]:
    current = {p.id: p.md5Checksum for p in items}
    with db:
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
                if not revisit or key in checked:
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
    db: sqlite3.Connection, key: str, faces: Sequence[Face], *, rotated: bool = False
) -> None:
    with db:
        # Replace only after successful extraction. Failed upgrades keep old matches.
        db.execute(
            "DELETE FROM photos WHERE id=? AND EXISTS (SELECT 1 FROM batch WHERE id=? AND outcome IS NULL)",
            (key, key),
        )
        db.execute(
            "INSERT INTO photos SELECT id,checksum,model FROM batch WHERE id=? AND outcome IS NULL",
            (key,),
        )
        db.executemany(
            "INSERT INTO faces VALUES(?,?,?,?,?,?,?)",
            ((key, *f.box, f.score, f.vector) for f in faces),
        )
        if rotated:
            db.execute("INSERT INTO rotation_checked VALUES(?)", (key,))
        db.execute("DELETE FROM failures WHERE id=?", (key,))
        db.execute("UPDATE batch SET outcome='ok' WHERE id=?", (key,))


def fail(db: sqlite3.Connection, key: str, code: str) -> None:
    with db:
        db.execute("INSERT OR IGNORE INTO failures VALUES(?)", (key,))
        db.execute("UPDATE batch SET outcome=? WHERE id=?", (code, key))
