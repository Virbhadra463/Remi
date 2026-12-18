"""Render entry point. No local bearer fallback or organizer operations."""

import asyncio
import base64
import os
import re
import sqlite3
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, closing, suppress
from pathlib import Path
from tempfile import TemporaryDirectory

from fastapi import FastAPI, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.middleware.cors import CORSMiddleware

from api import downloads, gallery, search_routes, videos
from api.check_drive import connect
from api.devices import Devices
from api.friends import Friends
from api.hosted import Query, Turso, restore
from api.models import paths


def recover(query: Query, key: bytes, path: Path) -> None:
    (generation,) = query("SELECT generation FROM remi_active WHERE id=1")
    body = restore(query, key, generation)
    path.write_bytes(body)
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)) as db:
        if (
            db.execute("PRAGMA quick_check").fetchone() != ("ok",)
            or not db.execute("SELECT 1 FROM photos LIMIT 1").fetchone()
        ):
            raise ValueError("invalid_snapshot")


def routes(friends: Friends, origin: str, app: FastAPI) -> None:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=[origin],
        allow_methods=["GET", "POST", "DELETE"],
        allow_headers=[
            "Authorization",
            "Content-Type",
            "X-Face-Consent",
            "X-Outfit-Consent",
        ],
        expose_headers=["Content-Disposition"],
    )
    app.dependency_overrides[search_routes.owner] = friends.owner
    for router in (
        friends.router,
        search_routes.router,
        gallery.router,
        downloads.router,
        videos.router,
    ):
        app.include_router(router)


async def cleanup(friends: Friends) -> None:
    ticks = 0
    while True:
        await asyncio.sleep(60)
        ticks += 1
        if ticks % 60 == 0 and friends.devices:
            with suppress(HTTPException):
                await run_in_threadpool(friends.devices.sweep)
        await run_in_threadpool(friends.prune)


def invited_emails() -> set[str]:
    # Separate batches let organizers append invitations with write-only access.
    return {
        address.strip().lower()
        for key, value in os.environ.items()
        if re.fullmatch(r"REMI_EMAILS(?:_[0-9]+)?", key)
        for address in value.split(",")
        if address.strip()
    }


def create() -> FastAPI:
    origin = os.getenv("REMI_WEB_ORIGIN", "")
    client = os.getenv("GOOGLE_CLIENT_ID", "")
    emails = invited_emails()
    friends = Friends(
        client, emails, open_registration=os.getenv("REMI_OPEN_REGISTRATION") == "true"
    )
    configured = bool(
        re.fullmatch(r"https://[a-z0-9.-]+", origin)
        and re.fullmatch(r"[0-9]+-[a-z0-9_-]+\.apps\.googleusercontent\.com", client)
        and (emails or friends.open_registration)
        and os.getenv("REMI_INDEX_KEY")
        and os.getenv("REMI_DRIVE_JSON")
        and os.getenv("TURSO_AUTH_TOKEN")
        and os.getenv("TURSO_DATABASE_URL")
        and os.getenv("GOOGLE_DRIVE_FOLDER_ID")
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        if not configured:
            yield
            return
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            credentials = folder / "drive.json"
            credentials.write_bytes(
                base64.b64decode(os.environ["REMI_DRIVE_JSON"], validate=True)
            )
            os.environ["GOOGLE_APPLICATION_CREDENTIALS"] = str(credentials)
            connect().session.close()
            paths()
            path = folder / "remi.sqlite3"
            recover(
                Turso(),
                base64.b64decode(os.environ["REMI_INDEX_KEY"], validate=True),
                path,
            )
            friends.devices = Devices(
                Turso(),
                base64.b64decode(os.environ["REMI_INDEX_KEY"], validate=True),
                client,
            )
            if not friends.open_registration:
                friends.devices.restrict(emails)
            search_routes.service.path = path
            task = asyncio.create_task(cleanup(friends))
            try:
                yield
            finally:
                task.cancel()
                with suppress(asyncio.CancelledError):
                    await task
                search_routes.service.references.clear()
                search_routes.service.saved.clear()

    app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    if configured:
        routes(friends, origin, app)

    @app.get("/health")
    def health() -> dict[str, str]:
        return {"status": "ok" if configured else "locked"}

    return app
