"""Session-only outfit references. No model files needed on the web server."""

import sqlite3
from dataclasses import dataclass

import numpy as np
from numpy.typing import NDArray

from api.index_store import OUTFIT_VERSION

Box = tuple[float, float, float, float]


@dataclass(frozen=True)
class Person:
    photo: str
    box: Box
    turns: int
    stamp: int | None
    folder: str
    vector: NDArray[np.float32]


def head(person: Person, face: Box, *, strict: bool) -> bool:
    left, top, right, bottom = person.box
    if right <= left or bottom <= top:
        return False
    x = ((face[0] + face[2]) / 2 - left) / (right - left)
    y = ((face[1] + face[3]) / 2 - top) / (bottom - top)
    for _ in range(person.turns):
        x, y = y, 1 - x
    if strict:
        return 0.16 <= x <= 0.84 and 0 <= y <= 0.34
    return -0.08 <= x <= 1.08 and -0.1 <= y <= 0.55


def suggestions(
    db: sqlite3.Connection,
    photos: dict[str, str],
    anchors: dict[str, Box],
    excluded: set[str],
) -> list[tuple[str, float, Box]]:
    if (
        not anchors
        or not db.execute(
            "SELECT 1 FROM sqlite_master WHERE type='table' AND name='outfits'"
        ).fetchone()
    ):
        return []
    faces: dict[str, list[Box]] = {}
    for key, l, t, r, b in db.execute("SELECT photo,x1,y1,x2,y2 FROM faces"):
        faces.setdefault(key, []).append((l, t, r, b))
    candidates = []
    sources: dict[str, list[Person]] = {}
    for key, l, t, r, b, turns, stamp, folder, blob in db.execute(
        """
        SELECT photo,x1,y1,x2,y2,turns,captured,folder,vector
        FROM outfits JOIN outfit_scans ON outfits.photo=outfit_scans.id WHERE version=?""",
        (OUTFIT_VERSION,),
    ):
        if key not in photos or len(blob) != 1536 or turns not in range(4):
            continue
        if key in excluded and key not in anchors:
            continue
        v = np.frombuffer(blob, dtype="<f2").astype(np.float32)
        if not np.isfinite(v).all():
            continue
        person = Person(key, (l, t, r, b), turns, stamp, folder, v)
        visible = [
            face for face in faces.get(key, []) if head(person, face, strict=False)
        ]
        if key in anchors:
            if visible == [anchors[key]] and head(person, anchors[key], strict=True):
                sources.setdefault(key, []).append(person)
        elif not visible:
            candidates.append(person)
    # Never guess which body belongs to a face in overlapping groups.
    refs = [sources[k][0] for k in anchors if len(sources.get(k, [])) == 1]
    if not refs or not candidates:
        return []
    matrix = np.stack([p.vector for p in refs])
    dates = np.array(
        [p.stamp if p.stamp is not None else -1 for p in refs], dtype=np.int64
    )
    folders = np.array([p.folder for p in refs])
    best: dict[str, tuple[float, Box]] = {}
    # Bound temporary matrices even on albums with hundreds of face hits.
    for offset in range(0, len(candidates), 64):
        batch = candidates[offset : offset + 64]
        data = np.stack([p.vector for p in batch])
        appearance = data[:, :512] @ matrix[:, :512].T
        upper = data[:, 512:640] @ matrix[:, 512:640].T
        lower = data[:, 640:] @ matrix[:, 640:].T
        for i, p in enumerate(batch):
            score = 0.66 * appearance[i] + 0.21 * upper[i] + 0.13 * lower[i]
            eligible = (appearance[i] >= 0.70) & (upper[i] >= 0.62) & (lower[i] >= 0.40)
            if p.stamp is not None:
                same = dates // 86400 == p.stamp // 86400
                eligible &= same | (dates == -1)
                score += 0.035 * same + 0.025 * (np.abs(dates - p.stamp) <= 600)
            if p.folder:
                score += 0.02 * (folders == p.folder)
            value = float(np.max(score, where=eligible, initial=0))
            if value >= 0.84 and (p.photo not in best or best[p.photo][0] < value):
                best[p.photo] = (min(1.0, value), p.box)
    return sorted(
        [(k, v, b) for k, (v, b) in best.items()], key=lambda x: (-x[1], x[0])
    )[:48]
