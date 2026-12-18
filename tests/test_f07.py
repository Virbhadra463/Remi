import os
import sqlite3
from pathlib import Path
from unittest.mock import Mock

import pytest
from cryptography.exceptions import InvalidTag
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import cloud, friends, search_routes
from api.hosted import publish
from api.index_store import writer
from api.search import Review


def test_invitation_batches(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        os,
        "environ",
        {
            "REMI_EMAILS": "owner@example.org",
            "REMI_EMAILS_1": " Friend@example.org, OWNER@example.org, ",
            "REMI_EMAILS_2": "second@example.org",
            "REMI_EMAILS_BACKUP": "removed@example.org",
        },
    )
    assert cloud.invited_emails() == {
        "owner@example.org",
        "friend@example.org",
        "second@example.org",
    }


def test_locked(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    with TestClient(cloud.create()) as client:
        assert client.get("/health").json() == {"status": "locked"}
        assert client.get("/api/photos").status_code == 404


@pytest.mark.parametrize("opened", [False, True])
def test_access(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, opened: bool) -> None:
    path = tmp_path / "test.sqlite"
    with writer(path) as db, db:
        db.execute("INSERT INTO photos VALUES('pic','revision','test')")
    monkeypatch.setattr(search_routes.service, "path", path)
    monkeypatch.setattr(search_routes.service, "references", {})
    app = FastAPI()
    gate = friends.Friends(
        "test",
        set() if opened else {"a@gmail.com", "b@gmail.com"},
        open_registration=opened,
    )
    cloud.routes(gate, "https://example.com", app)
    verify = Mock()
    monkeypatch.setattr(friends, "verify", verify)
    with TestClient(app) as c:

        def login(
            email: str, status: int = 200, verified: bool = True
        ) -> dict[str, str]:
            data = c.post("/api/challenge").json()
            assert data["registration"] == ("open" if opened else "invite")
            verify.return_value = {
                "nonce": data["nonce"],
                "email": email,
                "sub": "account-" + email,
                "email_verified": verified,
            }
            body = {"nonce": data["nonce"], "credential": "token"}
            res = c.post("/api/session", json=body)
            verify.assert_called_with("token", "test")
            assert res.status_code == status
            assert c.post("/api/session", json=body).status_code == 401
            return {"Authorization": "Bearer " + res.json().get("token", "")}

        if opened:
            guest = login("unknown@example.org")
            assert c.get("/api/photos", headers=guest).status_code == 200
            assert c.delete("/api/session", headers=guest).status_code == 204
        else:
            login("unknown@gmail.com", 403)
        login("a@gmail.com", 403, False)
        for method, route in [
            ("GET", "photos"),
            ("GET", "photos/" + "a" * 64),
            ("POST", "download"),
            ("POST", "search"),
            ("GET", "search"),
            ("GET", "search/outfits"),
            ("POST", "search/nearby"),
            ("POST", "search/review"),
            ("DELETE", "search"),
        ]:
            assert c.request(method, "/api/" + route).status_code == 401
        a = login("a@gmail.com")
        assert c.get("/api/search/outfits", headers=a).json() == {"available": False}
        user = next(iter(gate.sessions))
        b = login("b@gmail.com")
        key = c.get("/api/photos", headers=a).json()[0]
        assert c.get("/api/photos/" + key, headers=b).status_code == 404
        assert (
            c.post(
                "/api/download", headers=b, json={"keys": [key], "archive": True}
            ).status_code
            == 404
        )
        assert c.post("/api/search", headers=b, content=b"image").status_code == 403
        search_routes.service.references[user] = Review(b"private")
        assert c.get("/api/search", headers=b).status_code == 404
        assert c.delete("/api/search", headers=b).status_code == 204
        assert user in search_routes.service.references
        assert c.delete("/api/session", headers=a).status_code == 204
        assert user not in search_routes.service.references
        assert c.get("/api/photos", headers=a).status_code == 401
        gate.emails.clear()
        gate.open_registration = False
        assert c.get("/api/photos", headers=b).status_code == 401
        gate.prune()
        assert not gate.sessions


def test_restart(tmp_path: Path) -> None:
    store = sqlite3.connect(":memory:")

    def query(sql: str, *args: str) -> list[str]:
        return [r[0] for r in store.execute(sql, args)]

    key = tmp_path / "key"
    with writer(tmp_path / "local") as db, db:
        db.execute("INSERT INTO photos VALUES('pic','rev','model')")
        db.commit()
        publish(query, db, key)
    for name in ["boot", "restart"]:
        cloud.recover(query, key.read_bytes(), tmp_path / name)
    assert (tmp_path / "boot").read_bytes() == (tmp_path / "restart").read_bytes()
    with pytest.raises(InvalidTag):
        cloud.recover(query, bytes(32), tmp_path / "bad")
    assert not (tmp_path / "bad").exists()
    store.close()
