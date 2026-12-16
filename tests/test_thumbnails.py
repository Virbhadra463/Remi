import sqlite3
from io import BytesIO
from pathlib import Path
from time import time
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from api import gallery, search_routes
from api.drive import DriveError, Inventory, Item
from api.index_store import writer
from api.main import app
from api.thumbnail_store import MAX_AGE, Store, encode, identity, scope


def listing(rev: str = "v") -> Inventory:
    return Inventory(1, 1, (Item(id="pic", mimeType="image/jpeg", md5Checksum=rev),))


def test_persistent_revisions(tmp_path: Path) -> None:
    index = tmp_path / "faces.sqlite3"
    store = Store(index)
    store.initialize()
    key = identity("root", "pic", "v")
    jpeg = encode(Image.new("RGB", (1800, 1200)))
    with Image.open(BytesIO(jpeg)) as image:
        assert image.size == (480, 320)
        assert not image.getexif()
    store.put(key, jpeg)
    assert store.get(key, b"a") is None
    store.validate("root", b"a", listing(), time() - MAX_AGE - 1)
    assert store.get(key, b"a") is None
    assert store.get(key, b"a", live=True) == jpeg
    store.validate("root", b"a", listing(), time() - 1)
    assert Store(index).get(key, b"a") == jpeg
    assert store.get(key, b"other") is None
    assert store.get(identity("other", "pic", "v"), b"a") is None
    assert store.get(identity("root", "pic", "changed"), b"a") is None
    store.validate("root", b"a", listing("changed"), time())
    store.validate("root", b"a", listing(), time() - 1)
    assert key not in store.existing()
    store.put(key, jpeg)
    assert store.get(key, b"a") is None
    assert not index.exists()


def test_private_disk_route(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    index = tmp_path / "index.sqlite"
    credentials = tmp_path / "key"
    credentials.write_text("test")
    with writer(index) as db, db:
        db.execute("INSERT INTO photos VALUES('pic','v','model')")
    store = Store(index)
    store.initialize()
    key = identity("root", "pic", "v")
    data = encode(Image.new("RGB", (80, 80)))
    store.put(key, data)
    store.validate("root", scope("root", credentials), listing(), time())
    token = "x" * 43
    headers = {"Authorization": "Bearer " + token}
    monkeypatch.setenv("REMI_SEARCH_KEYS", token)
    monkeypatch.setenv("REMI_ORGANIZER_KEY", token)
    monkeypatch.setattr(search_routes.service, "path", index)
    monkeypatch.setattr(gallery, "drive_config", lambda: ("root", credentials))
    monkeypatch.setattr(gallery, "refresh", Mock())
    offline = Mock(side_effect=DriveError("offline"))
    monkeypatch.setattr(gallery, "connect", offline)
    with TestClient(app, client=("127.0.0.1", 3300)) as client:
        url = "/api/photos/" + client.get("/api/photos", headers=headers).json()[0]
        assert client.get(url).status_code == 401
        assert client.get(url, headers=headers).content == data
        assert client.get(url + "?prefetch=true", headers=headers).content == data
        offline.assert_not_called()
        assert client.get(url + "?large=true", headers=headers).status_code == 502
        with sqlite3.connect(index) as db:
            db.execute("UPDATE photos SET checksum='v2'")
        assert client.get(url, headers=headers).status_code == 502
        with sqlite3.connect(index) as db:
            db.execute("UPDATE photos SET checksum='v'")
        credentials.write_text("different")
        assert client.get(url, headers=headers).status_code == 502
        with sqlite3.connect(index) as db:
            db.execute("DELETE FROM photos")
        assert client.get(url, headers=headers).status_code == 404


def test_refresh_revokes_removed_tiles(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from unittest.mock import MagicMock

    creds = tmp_path / "creds"
    creds.write_text("test")
    account = scope("root", creds)
    store = Store(tmp_path / "index.sqlite")
    store.initialize()
    key = identity("root", "pic", "v")
    store.put(key, encode(Image.new("RGB", (80, 80))))
    store.validate("root", account, listing(), time() - MAX_AGE - 1)
    drive = MagicMock(root="root")
    drive.scan.side_effect = [
        DriveError("incomplete_search"),
        listing(),
        Inventory(1, 1, ()),
    ]
    monkeypatch.setattr(gallery, "connect", lambda: drive)
    monkeypatch.setattr(gallery, "drive_config", lambda: ("root", creds))
    refresh = gallery.AccessRefresh()
    for expected in (False, True, False):
        refresh.lock.acquire()
        refresh.refresh(store)
        assert bool(store.get(key, account)) == expected
    assert not store.existing()
