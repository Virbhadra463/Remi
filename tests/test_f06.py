from io import BytesIO
from pathlib import Path
from unittest.mock import MagicMock
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from api import downloads, search_routes
from api.drive import DriveError, Item
from api.index_store import writer
from api.main import app


def test_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key, other = "a" * 43, "b" * 43
    monkeypatch.setenv("REMI_ORGANIZER_KEY", key)
    monkeypatch.setenv("REMI_SEARCH_KEYS", key + "," + other)
    path = tmp_path / "index.sqlite"
    monkeypatch.setattr(search_routes.service, "path", path)
    with writer(path) as db, db:
        db.executemany(
            "INSERT INTO photos VALUES(?, 'rev', 'model')",
            [("first",), ("second",), ("lost",)],
        )
    drive = MagicMock()

    def authorize(photo: str, checksum: str) -> Item:
        assert checksum == "rev"
        if photo == "lost":
            raise DriveError("secret")
        return Item(id=photo, name="trip.jpg", mimeType="image/jpeg")

    drive.authorize_photo.side_effect = authorize
    data = {"first": b"\xff\x00original", "second": b"other\x00"}
    drive.read_photo.side_effect = data.__getitem__
    monkeypatch.setattr(downloads, "connect", lambda: drive)
    auth = {"Authorization": "Bearer " + key}
    url = "/api/download"
    with TestClient(app, client=("127.0.0.1", 3300)) as client:
        keys = client.get("/api/photos", headers=auth).json()
        batch = {"keys": keys, "archive": True}
        assert client.post(url, json=batch).status_code == 401
        assert (
            client.post(
                url, json=batch, headers={"Authorization": "Bearer " + other}
            ).status_code
            == 403
        )
        for invalid, code in [
            ([], 422),
            (["first"], 422),
            ([keys[0]] * 2, 422),
            ([keys[0], "0" * 64], 404),
        ]:
            assert (
                client.post(
                    url, json={"keys": invalid, "archive": True}, headers=auth
                ).status_code
                == code
            )
        drive.authorize_photo.assert_not_called()
        single = client.post(
            url, json={"keys": keys[:1], "archive": False}, headers=auth
        )
        assert single.content == data["first"]
        assert "trip.jpg" in single.headers["content-disposition"]
        assert "no-store" in single.headers["cache-control"]
        failed = client.post(
            url, json={"keys": keys[2:], "archive": False}, headers=auth
        )
        assert failed.status_code == 502 and "secret" not in failed.text
        for count in (2, 3):
            response = client.post(
                url, json={"keys": keys[:count], "archive": True}, headers=auth
            )
            with ZipFile(BytesIO(response.content)) as z:
                assert z.read("trip.jpg") == data["first"]
                assert z.read("trip (2).jpg") == data["second"]
                assert len(z.namelist()) == count
                assert z.comment == f"Remi missing={count - 2}".encode()
                if count == 3:
                    assert z.read("Unavailable.txt").endswith(b"\n3")
                    assert b"secret" not in response.content


def test_safe_names() -> None:
    used: set[str] = set()
    for name in (
        "../evil.exe",
        "CON.jpg",
        "a\\b.jpg",
        "A_B.JPG",
        "a_b (2).jpg",
        "雪" * 300 + ".png",
    ):
        result = downloads.filename(name, used)
        assert "/" not in result and "\\" not in result and len(result.encode()) < 255
        assert result not in {"CON.jpg", "evil.exe"} and not result.endswith(".exe")
    assert len(used) == 6
