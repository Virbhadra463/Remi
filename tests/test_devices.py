import sqlite3
from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from api import friends, search_routes
from api.devices import Devices
from api.index_store import Face, writer


def test_browser_restart(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "test.sqlite"
    with writer(path):
        pass
    db = sqlite3.connect(":memory:", check_same_thread=False)

    def query(sql: str, *args: str) -> list[str]:
        return [r[0] for r in db.execute(sql, args)]

    vector = np.eye(1, 128, dtype="<f4").tobytes()
    engine = Mock(version="m")
    engine.extract.return_value = [Face((0, 0, 1, 1), 1, vector)]
    address = "friend@gmail.com"
    verify = Mock()
    monkeypatch.setattr(friends, "verify", verify)

    def restart(allowed: bool = True) -> TestClient:
        app = FastAPI()
        gate = friends.Friends("client", {address} if allowed else set())
        gate.devices = Devices(query, b"a" * 32, "client")
        service = search_routes.SearchService(path, engine)
        monkeypatch.setattr(search_routes, "service", service)
        monkeypatch.setattr(friends, "service", service)
        app.dependency_overrides[search_routes.owner] = gate.owner
        app.include_router(gate.router)
        app.include_router(search_routes.router)
        return TestClient(app)

    def login(c: TestClient, remember: bool = True) -> dict[str, str]:
        nonce = c.post("/api/challenge").json()["nonce"]
        verify.return_value = {
            "nonce": nonce,
            "sub": "test",
            "email": address,
            "email_verified": True,
        }
        result = c.post(
            "/api/session",
            json={"nonce": nonce, "credential": "token", "remember": remember},
        )
        assert result.status_code == 200
        return dict(result.json())

    def resume(c: TestClient, secret: str, status: int = 200) -> None:
        response = c.post("/api/session/restore", json={"device": secret})
        assert response.status_code == status
        if status == 200:
            assert set(response.json()) == {"token"}
            c.headers["Authorization"] = "Bearer " + response.json()["token"]

    with restart() as c:
        assert "device" not in login(c, False)
        data = login(c)
        secret = data["device"]
        resume(c, secret)
        assert c.headers["Authorization"] == "Bearer " + data["token"]
        assert (
            c.post(
                "/api/search",
                headers={
                    "X-Face-Consent": "yes",
                    "X-Outfit-Consent": "yes",
                    "Content-Type": "image/jpeg",
                },
                content=b"fake_selfie",
            ).status_code
            == 200
        )
        dump = " ".join(db.iterdump())
        assert all(
            x not in dump
            for x in [secret, address, "fake_selfie", data["token"], vector.hex()]
        )
    with restart() as c:
        resume(c, "x" * 43, 401)
        resume(c, secret)
        assert c.get("/api/search").status_code == 200
        assert next(iter(search_routes.service.references.values())).outfits
        assert c.delete("/api/search").status_code == 204
    with restart() as c:
        resume(c, secret)
        assert c.get("/api/search").status_code == 404
        assert c.delete("/api/session").status_code == 204
        resume(c, secret, 401)
        old = login(c)["device"]
        secret = login(c)["device"]
        resume(c, old, 401)
    with restart(False) as c:
        resume(c, secret, 401)
    with restart() as c:
        resume(c, secret, 401)
        secret = login(c)["device"]
        db.execute("UPDATE remi_devices SET expires=0")
        resume(c, secret, 401)
    db.close()


def test_sealed_reference() -> None:
    db = sqlite3.connect(":memory:")

    def query(sql: str, *args: str) -> list[str]:
        return [r[0] for r in db.execute(sql, args)]

    store = Devices(query, b"x" * 32, "client")
    secret, grant = store.issue("a")
    store.save(grant, b"a" * 512)
    store.issue("b")
    db.execute(
        "UPDATE remi_devices SET payload=(SELECT payload FROM remi_devices WHERE device!=?) WHERE device=?",
        (grant.device, grant.device),
    )
    with pytest.raises(HTTPException, match="device_expired"):
        store.restore(secret)
    db.close()
