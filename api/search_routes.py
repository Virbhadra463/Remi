"""Local preview only. Each private bearer key has its own memory-only reference."""

import hashlib
import hmac
import os
import sqlite3
from pathlib import Path
from threading import Lock
from typing import Annotated

import cv2
from dotenv import dotenv_values
from fastapi import APIRouter, Depends, Header, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pydantic import BaseModel

from api.check_drive import ROOT
from api.indexing import Extractor
from api.search import Match, SearchError, rank, reference
from api.vision import OpenCVFaces

router = APIRouter(prefix="/api/search", tags=["Selfie search"])
MAX_SELFIE = 12 * 1024 * 1024
auth = HTTPBearer(auto_error=False)


class Result(BaseModel):
    photo_key: str
    similarity: float
    box: tuple[float, float, float, float]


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
        self.references: dict[bytes, bytes] = {}

    def results(
        self, user: bytes, data: bytes | None, consent: bool = False
    ) -> list[Result]:
        with self.lock:
            if data is None and user not in self.references:
                raise HTTPException(404, "no_reference")
            if not self.path.is_file():
                raise HTTPException(503, "index_missing")
            try:
                if self.engine is None:
                    self.engine = OpenCVFaces()
                vector = (
                    reference(self.engine, data, consent=consent)
                    if data is not None
                    else self.references[user]
                )
                matches = rank(self.path, self.engine.version, vector)
            except SearchError as exc:
                raise HTTPException(422, str(exc)) from None
            except (sqlite3.Error, OSError, ValueError, cv2.error):
                raise HTTPException(503, "search_unavailable") from None
            self.references[user] = vector
            return [present(user, m) for m in matches]


def present(user: bytes, match: Match) -> Result:
    key = hmac.digest(user, match.photo.encode(), "sha256").hex()
    return Result(photo_key=key, similarity=round(match.score, 5), box=match.box)


service = SearchService(ROOT / "data" / "remi.sqlite3")


@router.post("")
async def search(
    request: Request,
    response: Response,
    user: Owner,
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
    return await run_in_threadpool(service.results, user, bytes(data), True)


@router.get("")
def current(response: Response, user: Owner) -> list[Result]:
    response.headers["Cache-Control"] = "no-store"
    return service.results(user, None)


@router.delete("", status_code=204)
def delete(user: Owner) -> Response:
    with service.lock:
        service.references.pop(user, None)
    return Response(status_code=204, headers={"Cache-Control": "no-store"})
