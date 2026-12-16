from io import BytesIO
from pathlib import Path
from queue import LifoQueue
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient
from PIL import Image

from api import gallery, search_routes
from api.drive import FOLDER, Drive, DriveError
from api.index_store import writer
from api.main import app


def test_thumbnail_budget() -> None:
    cache = gallery.Thumbnails(5)
    a, b, c = (("trip", name, "v1") for name in "abc")
    cache.put(a, b"aa")
    cache.put(b, b"bb")
    assert cache.get(a) == b"aa"
    cache.put(c, b"cc")
    assert cache.get(b) is None and cache.size == 4
    cache.put(a, b"x")
    assert cache.size == 3
    cache.put(b, b"oversize")
    assert cache.get(b) is None and cache.size == 3


def test_cached_preview_requires_live_access(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "credentials"
    monkeypatch.setattr(search_routes.service, "path", tmp_path / "test.sqlite")
    path.touch()
    drive = Mock(root="root")
    drive.indexed_photo.side_effect = [
        None,
        "url",
        "url",
        "new",
        DriveError("outside_folder"),
    ]
    connection = Mock(return_value=drive)
    small = Mock(side_effect=[b"old", b"updated"])
    monkeypatch.setattr(gallery, "drive_config", lambda: ("root", path))
    monkeypatch.setattr(gallery, "connect", connection)
    monkeypatch.setattr(gallery, "clients", LifoQueue())
    monkeypatch.setattr(gallery, "thumbnails", gallery.Thumbnails())
    monkeypatch.setattr(gallery, "small_preview", small)
    assert gallery.preview("id", "v1", False, prefetch=True) == b""
    assert gallery.preview("id", "v1", False) == b"old"
    assert gallery.preview("id", "v1", False) == b"old"
    assert gallery.preview("id", "v2", False) == b"updated"
    with pytest.raises(DriveError, match="outside_folder"):
        gallery.preview("id", "v2", False)
    connection.assert_called_once()
    assert drive.indexed_photo.call_count == 5
    assert small.call_count == 2
    drive.read_photo.assert_not_called()
    drive.session.close.assert_called_once()


def test_local_gallery(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    key = "a" * 43
    other = "b" * 43
    monkeypatch.setenv("REMI_ORGANIZER_KEY", key)
    monkeypatch.setenv("REMI_SEARCH_KEYS", key + "," + other)
    path = tmp_path / "index.sqlite"
    monkeypatch.setattr(search_routes.service, "path", path)
    with writer(path) as db, db:
        db.execute("INSERT INTO photos VALUES('private_photo','checksum','model')")
    image = BytesIO()
    Image.new("RGB", (80, 64)).save(image, "JPEG")
    preview = Mock(return_value=image.getvalue())
    monkeypatch.setattr(gallery, "preview", preview)
    auth = {"Authorization": "Bearer " + key}
    with TestClient(app, client=("127.0.0.1", 3300)) as client:
        assert client.get("/api/photos").status_code == 401
        assert (
            client.get(
                "/api/photos", headers={"Authorization": "Bearer " + other}
            ).status_code
            == 403
        )
        assert client.get("/api/photos/private_photo", headers=auth).status_code == 404
        preview.assert_not_called()
        data = client.get("/api/photos", headers=auth)
        assert "private_photo" not in data.text and len(data.json()) == 1
        url = "/api/photos/" + data.json()[0]
        assert client.get(url).status_code == 401
        response = client.get(url + "?large=true", headers=auth)
        assert response.content == image.getvalue()
        assert "no-store" in response.headers["cache-control"]
        preview.assert_called_once_with("private_photo", "checksum", True)
        preview.side_effect = DriveError("private_photo")
        failure = client.get(url, headers=auth)
        assert failure.status_code == 502 and "private_photo" not in failure.text


@pytest.mark.parametrize("case", ["ok", "removed", "cycle", "changed", "trashed"])
def test_live_membership(case: str) -> None:
    data: dict[str, dict[str, object]] = {
        "photo": {
            "id": "photo",
            "mimeType": "image/jpeg",
            "md5Checksum": "rev",
            "parents": ["sub"],
        },
        "sub": {
            "id": "sub",
            "mimeType": FOLDER,
            "parents": ["root"],
            "trashed": case == "trashed",
        },
        "root": {"id": "root", "mimeType": FOLDER},
    }
    if case == "removed":
        data["sub"]["parents"] = []
    if case == "cycle":
        data["sub"]["parents"] = ["sub"]

    def get(url: str, **kwargs: object) -> Mock:
        response = Mock(status_code=200)
        response.json.return_value = data[url.split("/")[-1]]
        response.__enter__ = Mock(return_value=response)
        response.__exit__ = Mock(return_value=False)
        return response

    session = Mock()
    session.get.side_effect = get
    drive = Drive(session, "root")
    if case == "ok":
        drive.indexed_photo("photo", "rev")
        assert session.get.call_count == 3
    else:
        with pytest.raises(DriveError):
            drive.indexed_photo("photo", "old" if case == "changed" else "rev")
        with pytest.raises(DriveError, match="outside_scan"):
            drive.read_photo("photo")
