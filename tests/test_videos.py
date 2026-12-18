import hashlib
from io import BytesIO
from unittest.mock import MagicMock
from zipfile import ZipFile

import pytest
from fastapi.testclient import TestClient

from api import videos
from api.drive import FOLDER, Drive, DriveError, Item
from api.main import app


def test_media_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    key = "a" * 43
    monkeypatch.setenv("REMI_SEARCH_KEYS", key + "," + "b" * 43)
    monkeypatch.setenv("REMI_ORGANIZER_KEY", key)
    monkeypatch.setattr(videos, "_inventory", ())
    root = {"id": "root", "mimeType": FOLDER}
    folder = {"id": "nested", "mimeType": FOLDER, "parents": ["root"]}
    data = b"12345" * 120000
    digest = hashlib.md5(data, usedforsecurity=False).hexdigest()
    rows = [
        {
            "id": str(i),
            "resourceKey": "key&extra" if i == 0 else None,
            "name": name,
            "mimeType": mime,
            "parents": ["nested"],
            "md5Checksum": digest,
            "size": len(data),
        }
        for i, (name, mime) in enumerate(
            [
                ("same.MOV", "video/quicktime"),
                ("same.MOV", "video/quicktime"),
                ("clip.MP4", "video/mp4"),
                ("low.LRF", "application/octet-stream"),
                ("img.heic", "image/heic"),
                ("readme.txt", "text/plain"),
            ]
        )
    ]
    drive = Drive(MagicMock(), "root")

    def get(path: str, params: dict[str, str]) -> MagicMock:
        res = MagicMock()
        res.__enter__.return_value = res
        result: object
        if path == "":
            result = {"files": [folder] if "'root'" in params["q"] else rows}
        elif path == "/root":
            result = root
        elif path == "/nested":
            result = folder
        else:
            result = rows[int(path[1:])]
        res.json.return_value = result
        res.iter_content.return_value = [data[:250000], data[250000:]]
        return res

    monkeypatch.setattr(drive, "_get", get)
    monkeypatch.setattr(videos, "connect", lambda: drive)
    assert len(drive.scan().photos) == 1
    with TestClient(app, client=("127.0.0.1", 9999)) as client:
        route = "/api/videos"
        assert client.get(route).status_code == 401
        client.headers["Authorization"] = "Bearer " + "b" * 43
        assert client.get(route).status_code == 403
        client.headers["Authorization"] = "Bearer " + key
        result = client.get(route).json()
        assert result[0]["drive_url"] == (
            "https://drive.google.com/file/d/0/view?resourcekey=key%26extra"
        )
        assert result[1]["drive_url"] == "https://drive.google.com/file/d/1/view"
        assert [v["name"] for v in result] == [
            "same.MOV",
            "same.MOV",
            "clip.MP4",
            "low.LRF",
        ]
        keys = [v["key"] for v in result]
        endpoint = route + "/download"
        for k in keys:
            assert (
                client.post(endpoint, json={"archive": False, "keys": [k]}).content
                == data
            )
        assert (
            client.post(
                endpoint, json={"archive": True, "keys": ["0" * 64]}
            ).status_code
            == 404
        )
        assert (
            client.post(endpoint, json={"archive": True, "keys": keys * 2}).status_code
            == 422
        )
        for selection in [keys, keys[:2]]:
            download = client.post(endpoint, json={"archive": True, "keys": selection})
            with ZipFile(BytesIO(download.content)) as z:
                assert (
                    z.namelist()
                    == ["same.MOV", "same (2).MOV", "clip.MP4", "low.LRF"][
                        : len(selection)
                    ]
                )
                assert all(z.read(name) == data for name in z.namelist())
                assert z.comment == b"Remi missing=0"
        rows[0]["trashed"] = True
        assert (
            client.post(endpoint, json={"archive": False, "keys": keys[:1]}).status_code
            == 502
        )
        with ZipFile(
            BytesIO(client.post(endpoint, json={"archive": True, "keys": keys}).content)
        ) as z:
            assert z.comment == b"Remi missing=1"
        rows[1]["md5Checksum"] = "bad"
        with pytest.raises(DriveError, match="content_changed"):
            list(drive.stream_video("1", "bad"))
        assert not Item(id="test", mimeType="image/heic", name="x.mov").is_video()
