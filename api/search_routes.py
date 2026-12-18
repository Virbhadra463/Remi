"""Local preview only. Each private bearer key has its own memory-only reference."""

import hashlib
import hmac
import os
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path
from threading import Lock
from typing import Annotated, Literal

import cv2
from dotenv import dotenv_values
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from google.auth.exceptions import GoogleAuthError
from pydantic import BaseModel

from api.check_drive import ROOT, connect
from api.devices import Devices, Grant
from api.drive import DriveError
from api.index_store import OUTFIT_VERSION
from api.indexing import Extractor
from api.search import Match, Review, SearchError, rank, reference
from api.vision import OpenCVFaces

router = APIRouter(prefix="/api/search", tags=["Selfie search"])
MAX_SELFIE = 12 * 1024 * 1024
auth = HTTPBearer(auto_error=False)


class Result(BaseModel):
    photo_key: str
    similarity: float
    box: tuple[float, float, float, float] | None
    review_key: str
    kind: str
    delta: int | None
    can_undo: bool


class Decision(BaseModel):
    answer: Literal["yes", "no", "skip", "undo"]
    review_key: str


def owner(
    request: Request,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(auth)],
) -> bytes:
    if request.client is None or request.client.host not in {"127.0.0.1", "::1"}:
        raise HTTPException(403, "local_only")
    config = dotenv_values(ROOT / ".env.local", interpolate=False)
    raw = os.getenv("REMI_SEARCH_KEYS") or config.get("REMI_SEARCH_KEYS") or ""
    keys = [item.strip().encode() for item in raw.split(",") if len(item.strip()) >= 32]
    if not keys:
        raise HTTPException(503, "search_not_configured")
    if not credentials or not any(
        hmac.compare_digest(credentials.credentials.encode(), k) for k in keys
    ):
        raise HTTPException(401, "invalid_key")
    return hashlib.sha256(credentials.credentials.encode()).digest()


Owner = Annotated[bytes, Depends(owner)]


class SearchService:
    def __init__(self, path: Path, engine: Extractor | None = None):
        self.path = path
        self.engine = engine
        self.lock = Lock()
        self.references: dict[bytes, Review] = {}
        self.saved: dict[bytes, tuple[Devices, Grant]] = {}

    def results(
        self,
        user: bytes,
        data: bytes | None,
        consent: bool = False,
        outfit_consent: bool = False,
    ) -> list[Result]:
        with self.lock:
            if data is None and user not in self.references:
                raise HTTPException(404, "no_reference")
            if not self.path.is_file():
                raise HTTPException(503, "index_missing")
            try:
                if self.engine is None:
                    self.engine = OpenCVFaces()
                state = (
                    Review(
                        reference(self.engine, data, consent=consent),
                        outfits=outfit_consent,
                    )
                    if data is not None
                    else self.references[user]
                )
                result = self.render(user, state)
            except SearchError as exc:
                raise HTTPException(422, str(exc)) from None
            except (sqlite3.Error, OSError, ValueError, cv2.error):
                raise HTTPException(503, "search_unavailable") from None
            if data is not None and user in self.saved:
                devices, grant = self.saved[user]
                devices.save(grant, state.reference, state.outfits)
            self.references[user] = state
            return result

    def render(self, user: bytes, state: Review) -> list[Result]:
        if self.engine is None:
            raise HTTPException(404, "no_reference")
        matches = rank(self.path, self.engine.version, state.reference, state)
        state.shown = {m.key: m for m in matches}
        return [present(user, m, bool(state.history)) for m in matches]

    def decide(self, user: bytes, decision: Decision) -> list[Result]:
        with self.lock:
            state = self.references.get(user)
            if state is None:
                raise HTTPException(404, "no_reference")
            previous = state.history.copy()
            if decision.answer == "undo":
                if not state.history or state.history[-1][0].key != decision.review_key:
                    raise HTTPException(409, "stale_review")
                state.history.pop()
            else:
                match = state.shown.get(decision.review_key)
                if not match or match.kind == "confirmed":
                    raise HTTPException(409, "stale_review")
                if decision.answer != "skip":
                    state.history.append((match, decision.answer == "yes"))
            try:
                return self.render(user, state)
            except (sqlite3.Error, SearchError, ValueError):
                state.history = previous
                raise HTTPException(503, "search_unavailable") from None


def present(user: bytes, match: Match, can_undo: bool) -> Result:
    key = hmac.digest(user, match.photo.encode(), "sha256").hex()
    return Result(
        photo_key=key,
        similarity=round(match.score, 5),
        box=match.box,
        review_key=match.key,
        kind=match.kind,
        delta=match.delta,
        can_undo=can_undo,
    )


service = SearchService(ROOT / "data" / "remi.sqlite3")


@router.post("")
async def search(
    request: Request,
    response: Response,
    user: Owner,
    x_outfit_consent: Annotated[str | None, Header()] = None,
    x_face_consent: Annotated[str | None, Header()] = None,
) -> list[Result]:
    if x_face_consent != "yes":
        raise HTTPException(403, "consent_required")
    if request.headers.get("content-type", "").split(";")[0] not in {
        "image/jpeg",
        "image/png",
        "image/webp",
        "image/heic",
        "image/heif",
    }:
        raise HTTPException(415, "unsupported_type")
    data = bytearray()
    async for chunk in request.stream():
        if len(data) + len(chunk) > MAX_SELFIE:
            raise HTTPException(413, "selfie_too_large")
        data.extend(chunk)
    if not data:
        raise HTTPException(422, "empty_selfie")
    response.headers["Cache-Control"] = "no-store"
    return await run_in_threadpool(
        service.results, user, bytes(data), True, x_outfit_consent == "yes"
    )


@router.get("")
def current(response: Response, user: Owner) -> list[Result]:
    response.headers["Cache-Control"] = "no-store"
    return service.results(user, None)


@router.get("/outfits")
def outfit_status(user: Owner, response: Response) -> dict[str, bool]:
    response.headers["Cache-Control"] = "no-store"
    try:
        with closing(
            sqlite3.connect(service.path.resolve().as_uri() + "?mode=ro", uri=True)
        ) as db:
            ready = db.execute(
                "SELECT 1 FROM outfits JOIN outfit_scans ON photo=id WHERE version=? LIMIT 1",
                (OUTFIT_VERSION,),
            ).fetchone()
            return {"available": bool(ready)}
    except sqlite3.Error:
        return {"available": False}


@router.post("/review")
def review(user: Owner, decision: Decision, response: Response) -> list[Result]:
    response.headers["Cache-Control"] = "no-store"
    return service.decide(user, decision)


@router.post("/nearby")
def nearby(user: Owner, response: Response) -> list[Result]:
    response.headers["Cache-Control"] = "no-store"
    with service.lock:
        state = service.references.get(user)
        if not state or not any(
            m.kind == "confirmed" and m.embedding is not None
            for m in state.shown.values()
        ):
            raise HTTPException(409, "confirm_face_first")
    try:
        drive = connect()
        with drive.session:
            inventory = drive.scan()
        times = {}
        for item in inventory.photos:
            capture = item.imageMediaMetadata
            if capture and capture.time and item.md5Checksum:
                try:
                    times[(item.id, item.md5Checksum)] = datetime.strptime(
                        capture.time, "%Y:%m:%d %H:%M:%S"
                    )
                except ValueError:
                    continue
    except (DriveError, OSError, ValueError, GoogleAuthError):
        raise HTTPException(502, "times_unavailable") from None
    with service.lock:
        if service.references.get(user) is not state:
            raise HTTPException(409, "stale_review")
        state.times = times
        return service.render(user, state)


@router.delete("", status_code=204)
def delete(user: Owner) -> Response:
    with service.lock:
        if user in service.saved:
            devices, grant = service.saved[user]
            devices.save(grant, None)
        service.references.pop(user, None)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
