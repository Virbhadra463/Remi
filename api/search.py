"""Read-only SFace ranking. No reference data is written to the index."""

import hmac
import secrets
import sqlite3
from bisect import bisect_left
from contextlib import closing
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

import numpy as np
from numpy.typing import NDArray

from api.indexing import Extractor, ImageError
from api.outfit_search import suggestions

# Initial candidate threshold, not a verified identity decision.
MIN_SIMILARITY = 0.40


class SearchError(Exception):
    """Stable, non-sensitive error code."""


@dataclass(frozen=True)
class Match:
    photo: str
    score: float
    box: tuple[float, float, float, float] | None
    key: str = ""
    kind: str = "match"
    delta: int | None = None
    embedding: bytes | None = field(default=None, repr=False)
    revision: str = ""


@dataclass
class Review:
    reference: bytes = field(repr=False)
    secret: bytes = field(default_factory=lambda: secrets.token_bytes(32), repr=False)
    # A repeated decision supersedes the earlier answer until undone.
    history: list[tuple[Match, bool]] = field(default_factory=list, repr=False)
    times: dict[tuple[str, str], datetime] = field(default_factory=dict, repr=False)
    shown: dict[str, Match] = field(default_factory=dict, repr=False)

    outfits: bool = False

    def token(self, photo: str, checksum: str, face: int | None = None) -> str:
        return hmac.digest(
            self.secret, f"{photo}:{checksum}:{face}".encode(), "sha256"
        ).hex()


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


def _support(
    vectors: NDArray[np.float32], examples: list[bytes]
) -> NDArray[np.float32]:
    if not examples:
        return np.zeros(len(vectors), dtype=np.float32)
    # Reward only evidence above a similarity floor. Cap each correction
    # so a single mistaken answer cannot dominate the original reference.
    evidence = np.stack([unit(blob) for blob in examples])
    return np.asarray(
        np.clip((vectors @ evidence.T).max(axis=1) - 0.30, 0.0, 0.5), dtype=np.float32
    )


def rank(
    path: Path, model: str, vector: bytes, review: Review | None = None
) -> list[Match]:
    target = unit(vector)
    state = review or Review(vector)
    decisions = {m.key: (m, yes) for m, yes in state.history}
    best: dict[str, Match] = {}
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        db.execute("BEGIN")
        photos = dict(
            db.execute("SELECT id,checksum FROM photos WHERE model=?", (model,))
        )
        positives: list[bytes] = []
        negatives: list[bytes] = []
        rejected = set()
        for key, (match, yes) in decisions.items():
            if match.photo not in photos:
                continue
            # Exclude decisions on obsolete photo revisions.
            if match.revision != photos[match.photo]:
                continue
            if match.embedding is not None:
                (positives if yes else negatives).append(match.embedding)
            if yes:
                best[match.photo] = Match(
                    match.photo,
                    match.score,
                    match.box if match.embedding is not None else None,
                    key,
                    "confirmed",
                    match.delta,
                    match.embedding,
                    match.revision,
                )
            else:
                rejected.add(match.photo)
        cursor = db.execute(
            """SELECT photo,x1,y1,x2,y2,vector,faces.rowid
                FROM faces JOIN photos ON photos.id=faces.photo WHERE photos.model=?""",
            (model,),
        )
        while rows := cursor.fetchmany(512):
            vectors = np.stack([unit(r[5]) for r in rows])
            raw = vectors @ target
            positive = _support(vectors, positives)
            negative = _support(vectors, negatives)
            scores = raw + 0.32 * positive - 0.38 * negative
            # Stronger agreement with a manual Yes lowers the selfie threshold,
            # but never below Likely. Derived results never vote for other faces.
            automatic = (
                (raw >= MIN_SIMILARITY)
                & (positive >= 0.14)
                & (positive >= negative + 0.07)
                & (scores >= 0.52)
            )
            for row, score, promote in zip(rows, scores, automatic, strict=True):
                photo = row[0]
                current = best.get(photo)
                if score < (0.26 if review else MIN_SIMILARITY) or (
                    current and (current.kind == "confirmed" or current.score >= score)
                ):
                    continue
                key = state.token(photo, photos[photo], row[6])
                if key in decisions:
                    continue
                kind = "match" if score >= MIN_SIMILARITY else "possible"
                if promote:
                    kind = "auto"
                best[photo] = Match(
                    photo,
                    min(1.0, float(score)),
                    (row[1], row[2], row[3], row[4]),
                    key,
                    kind,
                    embedding=row[5],
                    revision=photos[photo],
                )

        outfits: list[Match] = []
        if state.outfits:
            sources = {
                m.photo: m.box
                for m in best.values()
                if m.embedding is not None
                and m.box is not None
                and (m.kind == "confirmed" or float(unit(m.embedding) @ target) >= 0.58)
            }
            for key, similarity, body in suggestions(
                db, photos, sources, set(best) | rejected
            ):
                outfits.append(
                    Match(
                        key,
                        similarity,
                        body,
                        state.token(key, photos[key]),
                        "outfit",
                        revision=photos[key],
                    )
                )
    ordered = sorted(
        best.values(), key=lambda m: (m.kind != "confirmed", -m.score, m.photo)
    )
    strong = [m for m in ordered if m.kind != "possible"]
    possible = [m for m in ordered if m.kind == "possible"][:24]
    # Only face confirmations are time anchors. Manual photo confirmations
    # must not create a chain of increasingly distant suggestions.
    anchors = sorted(
        state.times[(m.photo, m.revision)]
        for m in strong
        if m.kind == "confirmed"
        and m.embedding is not None
        and m.box
        and (m.photo, m.revision) in state.times
    )
    neighbors = []
    suggested = {m.photo for m in outfits}
    if anchors:
        for photo, checksum in photos.items():
            if photo in best or photo in rejected or photo in suggested:
                continue
            stamp = state.times.get((photo, checksum))
            if stamp is None:
                continue
            i = bisect_left(anchors, stamp)
            delta = min(
                abs((stamp - t).total_seconds()) for t in anchors[max(0, i - 1) : i + 1]
            )
            if delta <= 90:
                neighbors.append(
                    Match(
                        photo,
                        0,
                        None,
                        state.token(photo, checksum),
                        "nearby",
                        int(delta),
                        revision=checksum,
                    )
                )
    return (
        strong
        + outfits
        + possible
        + sorted(neighbors, key=lambda m: (m.delta or 0, m.photo))[:24]
    )
