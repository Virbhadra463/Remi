"""Explicit encrypted SQLite snapshot publication via Turso's libSQL HTTP API."""

import argparse
import base64
import os
import re
import secrets
import sqlite3
from pathlib import Path
from typing import Protocol

import requests
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from dotenv import dotenv_values

from api.check_drive import ROOT
from api.index_store import IndexStateError, pending, writer

CHUNK = 256 * 1024
KEY = ROOT / "secrets" / "index.key"


class Query(Protocol):
    def __call__(self, sql: str, *args: str) -> list[str]: ...


class Turso:
    def __init__(self) -> None:
        config = {**dotenv_values(ROOT / ".env.local", interpolate=False), **os.environ}
        host = re.fullmatch(
            r"(?:libsql|https)://((?:[a-z0-9-]+\.)+turso\.io)/?",
            config.get("TURSO_DATABASE_URL") or "",
        )
        self.token = config.get("TURSO_AUTH_TOKEN") or ""
        if not host or not self.token:
            raise IndexStateError("turso_configuration_missing_or_invalid")
        self.url = f"https://{host[1]}/v2/pipeline"

    def __call__(self, sql: str, *args: str) -> list[str]:
        stmt = {"sql": sql, "args": [{"type": "text", "value": v} for v in args]}
        response = requests.post(
            self.url,
            headers={"Authorization": f"Bearer {self.token}"},
            json={"requests": [{"type": "execute", "stmt": stmt}, {"type": "close"}]},
            allow_redirects=False,
            timeout=(10, 45),
        )
        response.raise_for_status()
        result = response.json()["results"][0]
        if result["type"] != "ok":
            raise IndexStateError("turso_statement_failed")
        return [str(r[0]["value"]) for r in result["response"]["result"]["rows"]]


def restore(query: Query, key: bytes, generation: str) -> bytes:
    parts = query(
        "SELECT body FROM remi_snapshots WHERE generation=? ORDER BY part", generation
    )
    encrypted = base64.b64decode("".join(parts), validate=True)
    return AESGCM(key).decrypt(encrypted[:12], encrypted[12:], generation.encode())


def publish(query: Query, db: sqlite3.Connection, keyfile: Path) -> None:
    if pending(db):
        raise IndexStateError("finish_or_resume_first")
    query(
        "CREATE TABLE IF NOT EXISTS remi_active (id INTEGER PRIMARY KEY, generation TEXT NOT NULL)"
    )
    query(
        "CREATE TABLE IF NOT EXISTS remi_snapshots (generation TEXT,part INTEGER,body TEXT,PRIMARY KEY(generation,part))"
    )
    previous = query("SELECT generation FROM remi_active WHERE id=1")
    if not keyfile.exists():
        if previous:
            raise IndexStateError("original_key_required")
        keyfile.parent.mkdir(parents=True, exist_ok=True)
        with keyfile.open("xb") as out:
            out.write(AESGCM.generate_key(bit_length=256))
    key = keyfile.read_bytes()
    if previous:
        restore(query, key, previous[0])
    generation = secrets.token_hex(16)
    nonce = os.urandom(12)
    snapshot = db.serialize()
    body = base64.b64encode(
        nonce + AESGCM(key).encrypt(nonce, snapshot, generation.encode())
    ).decode()
    for i in range(0, len(body), CHUNK):
        query(
            "INSERT INTO remi_snapshots VALUES(?,?,?)",
            generation,
            str(i // CHUNK),
            body[i : i + CHUNK],
        )
    if restore(query, key, generation) != snapshot:
        raise IndexStateError("verification_failed")
    query("INSERT OR REPLACE INTO remi_active VALUES(1,?)", generation)
    query("DELETE FROM remi_snapshots WHERE generation<>?", generation)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--publish",
        action="store_true",
        help="Upload encrypted local index and replace the previous snapshot",
    )
    args = parser.parse_args()
    try:
        query = Turso()
        if query("SELECT 1") != ["1"]:
            raise IndexStateError("turso_check_failed")
        if args.publish:
            path = ROOT / "data" / "remi.sqlite3"
            if not path.is_file():
                raise IndexStateError("no_local_index")
            with writer(path) as db:
                if (
                    not db.execute("SELECT 1 FROM batch LIMIT 1").fetchone()
                    and not db.execute("SELECT 1 FROM photos LIMIT 1").fetchone()
                ):
                    raise IndexStateError("empty_local_index")
                publish(query, db, KEY)
        print("Encrypted snapshot verified" if args.publish else "Turso connected")
        return 0
    except IndexStateError as exc:
        print(str(exc))
    except (
        OSError,
        sqlite3.Error,
        KeyError,
        IndexError,
        TypeError,
        ValueError,
        InvalidTag,
    ):
        print("Check Turso connectivity, token permissions and the original local key.")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
