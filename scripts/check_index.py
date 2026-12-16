"""Read-only local integrity check. No Drive access or photo identifiers."""

import json
import sqlite3
from contextlib import closing

import numpy as np

from api.check_drive import ROOT


def summary(db: sqlite3.Connection) -> dict[str, int]:
    if (
        db.execute("PRAGMA quick_check").fetchone() != ("ok",)
        or db.execute("PRAGMA foreign_key_check").fetchone()
    ):
        raise ValueError("database_integrity_failed")
    count = 0
    for x1, y1, x2, y2, score, blob in db.execute(
        "SELECT x1,y1,x2,y2,score,vector FROM faces"
    ):
        if not (0 <= x1 < x2 <= 1 and 0 <= y1 < y2 <= 1 and 0 <= score <= 1):
            raise ValueError("invalid_box")
        vector = np.frombuffer(blob, dtype="<f4")
        if vector.shape != (128,) or not np.isclose(np.linalg.norm(vector), 1.0):
            raise ValueError("invalid_embedding")
        count += 1
    return {
        "indexed": db.execute("SELECT count(*) FROM photos").fetchone()[0],
        "faces": count,
        "pending": db.execute(
            "SELECT count(*) FROM batch WHERE outcome IS NULL"
        ).fetchone()[0],
        "failed": db.execute(
            "SELECT count(*) FROM batch WHERE outcome NOT IN ('ok','deferred')"
        ).fetchone()[0],
    }


if __name__ == "__main__":
    path = ROOT / "data" / "remi.sqlite3"
    if not path.exists():
        raise SystemExit("No local batch yet")
    with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as db:
        print(json.dumps(summary(db)))
