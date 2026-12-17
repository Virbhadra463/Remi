"""Short-lived invitations and sessions for the hosted process only."""

import hashlib
import secrets
import time
from threading import Lock
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Response
from fastapi.security import HTTPAuthorizationCredentials
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import Request
from google.oauth2 import id_token
from pydantic import BaseModel, Field

from api.search_routes import auth, service


class FriendKey(bytes):
    """Only issued by the hosted dependency after session validation."""


class Login(BaseModel):
    credential: str = Field(min_length=1, max_length=8192)
    nonce: str = Field(pattern=r"^[A-Za-z0-9_-]{43}$")


def verify(token: str, client: str) -> dict[str, object]:
    claims = id_token.verify_oauth2_token(token, Request(), client)  # type: ignore[no-untyped-call]
    return dict(claims)


class Friends:
    def __init__(self, client: str, emails: set[str]) -> None:
        self.client = client
        self.emails = emails
        self.challenges: dict[str, float] = {}
        self.sessions: dict[bytes, tuple[str, float]] = {}
        self.lock = Lock()
        self.router = APIRouter(prefix="/api")
        self.router.add_api_route("/challenge", self.challenge, methods=["POST"])
        self.router.add_api_route("/session", self.login, methods=["POST"])
        self.router.add_api_route("/session", self.logout, methods=["DELETE"])

    def drop(self, user: bytes) -> None:
        self.sessions.pop(user, None)
        with service.lock:
            service.references.pop(user, None)

    def prune(self) -> None:
        with self.lock:
            now = time.monotonic()
            self.challenges = {n: t for n, t in self.challenges.items() if t > now}
            for user, (email, expires) in list(self.sessions.items()):
                if expires <= now or email not in self.emails:
                    self.drop(user)

    def challenge(self, response: Response) -> dict[str, str]:
        self.prune()
        nonce = secrets.token_urlsafe(32)
        with self.lock:
            if len(self.challenges) >= 256:
                raise HTTPException(429, "try_later")
            self.challenges[nonce] = time.monotonic() + 300
        response.headers["Cache-Control"] = "no-store"
        return {"nonce": nonce, "client": self.client}

    def login(self, login: Login, response: Response) -> dict[str, str]:
        with self.lock:
            if self.challenges.pop(login.nonce, 0) <= time.monotonic():
                raise HTTPException(401, "expired_challenge")
        try:
            claims = verify(login.credential, self.client)
        except (GoogleAuthError, ValueError, TypeError, KeyError, OSError):
            raise HTTPException(401, "invalid_identity") from None
        email = str(claims.get("email", "")).lower()
        if (
            claims.get("nonce") != login.nonce
            or not claims.get("sub")
            or claims.get("email_verified") is not True
            or not (email.endswith("@gmail.com") or claims.get("hd"))
            or email not in self.emails
        ):
            raise HTTPException(403, "not_invited")
        token = secrets.token_urlsafe(32)
        user = hashlib.sha256(token.encode()).digest()
        with self.lock:
            for previous, (address, _) in list(self.sessions.items()):
                if address == email:
                    self.drop(previous)
            self.sessions[user] = (email, time.monotonic() + 3600)
        response.headers["Cache-Control"] = "no-store"
        return {"token": token}

    def owner(
        self, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(auth)]
    ) -> bytes:
        if credentials:
            user = hashlib.sha256(credentials.credentials.encode()).digest()
            with self.lock:
                active = self.sessions.get(user)
                if active and active[0] in self.emails and active[1] > time.monotonic():
                    return FriendKey(user)
        raise HTTPException(401, "sign_in_required")

    def logout(
        self, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(auth)]
    ) -> Response:
        user = self.owner(credentials)
        with self.lock:
            self.drop(user)
        return Response(status_code=204, headers={"Cache-Control": "no-store"})
