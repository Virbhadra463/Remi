"""Thirty-day browser grants, independent from published album snapshots."""

import base64
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from fastapi import HTTPException

from api.hosted import Query
from api.index_store import IndexStateError

LIFETIME = 30 * 86400


@dataclass(frozen=True)
class Grant:
    device: str
    identity: str
    expires: int


class Devices:
    def __init__(self, query: Query, key: bytes, client: str) -> None:
        self.query = query
        self.namespace = hmac.digest(
            key, b"remi/trusted/v1/" + client.encode(), "sha256"
        )
        self.cipher = AESGCM(hmac.digest(self.namespace, b"payload", "sha256"))
        self.sql("""CREATE TABLE IF NOT EXISTS remi_devices(
            account TEXT PRIMARY KEY, device TEXT UNIQUE NOT NULL,
            expires INTEGER NOT NULL, payload TEXT NOT NULL)""")
        self.sweep()

    def sql(self, statement: str, *args: str) -> list[str]:
        try:
            return self.query(statement, *args)
        except (OSError, ValueError, KeyError, TypeError, IndexError, IndexStateError):
            raise HTTPException(503, "device_storage_unavailable") from None

    def sweep(self) -> None:
        self.sql("DELETE FROM remi_devices WHERE expires<=?", str(int(time.time())))

    def account(self, identity: str) -> str:
        return hmac.digest(self.namespace, identity.encode(), "sha256").hex()

    def restrict(self, emails: set[str]) -> None:
        if emails:
            placeholders = ",".join("?" for _ in emails)
            self.sql(
                f"DELETE FROM remi_devices WHERE account NOT IN ({placeholders})",
                *(self.account(email) for email in emails),
            )

    def revoke(self, identity: str) -> None:
        self.sql("DELETE FROM remi_devices WHERE account=?", self.account(identity))

    def seal(
        self, grant: Grant, reference: bytes | None = None, outfits: bool = False
    ) -> str:
        nonce = secrets.token_bytes(12)
        body = json.dumps(
            [
                grant.identity,
                grant.expires,
                reference.hex() if reference else "",
                outfits,
            ]
        ).encode()
        return base64.b64encode(
            nonce + self.cipher.encrypt(nonce, body, grant.device.encode())
        ).decode()

    def issue(self, identity: str) -> tuple[str, Grant]:
        secret = secrets.token_urlsafe(32)
        grant = Grant(
            hashlib.sha256(secret.encode()).hexdigest(),
            identity,
            int(time.time()) + LIFETIME,
        )
        self.sql(
            "INSERT OR REPLACE INTO remi_devices VALUES(?,?,?,?)",
            self.account(identity),
            grant.device,
            str(grant.expires),
            self.seal(grant),
        )
        return secret, grant

    def save(
        self, grant: Grant, reference: bytes | None, outfits: bool = False
    ) -> None:
        rows = self.sql(
            "UPDATE remi_devices SET payload=? WHERE device=? AND expires>? RETURNING device",
            self.seal(grant, reference, outfits),
            grant.device,
            str(int(time.time())),
        )
        if not rows:
            raise HTTPException(401, "device_expired")

    def restore(self, secret: str) -> tuple[Grant, bytes | None, bool]:
        device = hashlib.sha256(secret.encode()).hexdigest()
        rows = self.sql(
            "SELECT payload FROM remi_devices WHERE device=? AND expires>?",
            device,
            str(int(time.time())),
        )
        if rows:
            try:
                data = base64.b64decode(rows[0], validate=True)
                identity, expires, vector, outfits = json.loads(
                    self.cipher.decrypt(data[:12], data[12:], device.encode())
                )
                reference = bytes.fromhex(vector) if vector else None
                if expires > time.time() and (
                    reference is None or len(reference) == 512
                ):
                    return Grant(device, identity, expires), reference, outfits
            except (InvalidTag, ValueError, TypeError):
                pass
        raise HTTPException(401, "device_expired")
