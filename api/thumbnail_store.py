"""Private, disposable previews separate from the face database and snapshots."""

import hashlib
import sqlite3
from contextlib import closing
from io import BytesIO
from pathlib import Path
from time import time

from PIL import Image

from api.drive import Inventory

MAX_AGE = 600


def identity(root: str, file_id: str, checksum: str) -> bytes:
    return hashlib.sha256(f"{root}\x00{file_id}\x00{checksum}".encode()).digest()


def scope(root: str, credentials: Path) -> bytes:
    return hashlib.sha256(root.encode() + b"\0" + credentials.read_bytes()).digest()


def encode(image: Image.Image) -> bytes:
    image.thumbnail((480, 480))
    buf = BytesIO()
    image.convert("RGB").save(buf, "JPEG", quality=86)
    return buf.getvalue()


class Store:
    def __init__(self, index: Path):
        self.path = index.with_name("thumbnails.sqlite3")

    def initialize(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS tiles(id BLOB PRIMARY KEY, jpeg BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS allowed(id BLOB PRIMARY KEY);
                CREATE TABLE IF NOT EXISTS validation(scope BLOB, checked REAL);
            """)

    def validate(
        self, root: str, account: bytes, inventory: Inventory, started: float
    ) -> None:
        """Replace access state only after a complete listing. Older scans cannot win."""
        keys = [
            (identity(root, item.id, item.md5Checksum),)
            for item in inventory.photos
            if item.md5Checksum and not item.trashed
        ]
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("BEGIN IMMEDIATE")
            row = db.execute("SELECT checked FROM validation").fetchone()
            if row and row[0] > started and row[0] <= time():
                return
            db.execute("DELETE FROM allowed")
            db.executemany("INSERT OR IGNORE INTO allowed VALUES(?)", keys)
            db.execute("DELETE FROM tiles WHERE id NOT IN (SELECT id FROM allowed)")
            db.execute("DELETE FROM validation")
            db.execute("INSERT INTO validation VALUES(?,?)", (account, started))

    def existing(self) -> set[bytes]:
        with closing(sqlite3.connect(self.path)) as db:
            return {row[0] for row in db.execute("SELECT id FROM tiles")}

    def put(self, key: bytes, jpeg: bytes) -> None:
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute("INSERT OR REPLACE INTO tiles VALUES(?,?)", (key, jpeg))

    def get(self, key: bytes, account: bytes, *, live: bool = False) -> bytes | None:
        if not self.path.is_file():
            return None
        query = "SELECT jpeg FROM tiles WHERE id=?"
        args: tuple[object, ...] = (key,)
        if not live:
            now = time()
            query += """ AND id IN (SELECT id FROM allowed)
                AND EXISTS (SELECT 1 FROM validation WHERE scope=? AND checked BETWEEN ? AND ?)"""
            args += (account, now - MAX_AGE, now)
        with closing(
            sqlite3.connect(
                self.path.resolve().as_uri() + "?mode=ro", uri=True, timeout=0.2
            )
        ) as db:
            row = db.execute(query, args).fetchone()
        if row:
            try:
                with Image.open(BytesIO(row[0])) as image:
                    if image.format == "JPEG" and max(image.size) <= 480:
                        image.verify()
                        return bytes(row[0])
            except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
                pass
        return None
