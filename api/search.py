"""Read-only SFace ranking. No reference data is written to the index."""

import sqlite3
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from api.indexing import Extractor, ImageError

# Initial candidate threshold, not a verified identity decision.
MIN_SIMILARITY = 0.40


class SearchError(Exception):
    """Stable, non-sensitive error code."""


@dataclass(frozen=True)
class Match:
    photo: str
    score: float
    box: tuple[float, float, float, float]


def unit(blob: bytes) -> NDArray[np.float32]:
    if len(blob) != 512:
        raise SearchError("invalid_embedding")
    vector = np.frombuffer(blob, dtype="<f4")
    if not np.isclose(np.linalg.norm(vector), 1.0, atol=0.0001):
        raise SearchError("invalid_embedding")
    return vector


def reference(engine: Extractor, data: bytes, *, consent: bool) -> bytes:
    if not consent:
        raise SearchError("consent_required")
    try:
        faces = engine.extract(data)
    except ImageError:
        raise SearchError("unreadable_selfie") from None
    if not faces:
        raise SearchError("no_face")
    if len(faces) != 1:
        raise SearchError("multiple_faces")
    unit(faces[0].vector)
    return faces[0].vector


def rank(path: Path, model: str, vector: bytes) -> list[Match]:
    target = unit(vector)
    best: dict[str, Match] = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        cursor = db.execute(
            """SELECT photo,x1,y1,x2,y2,vector
            FROM faces JOIN photos ON photos.id=faces.photo WHERE photos.model=?""",
            (model,),
        )
        while rows := cursor.fetchmany(512):
            vectors = np.stack([unit(r[5]) for r in rows])
            scores = vectors @ target
            for row, score in zip(rows, scores, strict=True):
                photo = row[0]
                if score < MIN_SIMILARITY or (
                    photo in best and best[photo].score >= score
                ):
                    continue
                best[photo] = Match(
                    photo, min(1.0, float(score)), (row[1], row[2], row[3], row[4])
                )
    return sorted(best.values(), key=lambda m: (-m.score, m.photo))
