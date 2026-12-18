from pathlib import Path
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from api import gallery, search_routes
from api.drive import FOLDER, Drive
from api.index_store import writer
from api.main import app


def test_details(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "index"
    monkeypatch.setattr(search_routes.service, "path", path)
    key = "x" * 43
    monkeypatch.setenv("REMI_SEARCH_KEYS", key)
    monkeypatch.setenv("REMI_ORGANIZER_KEY", key)
    with writer(path) as db, db:
        db.executemany(
            "INSERT INTO photos VALUES(?, 'rev', 'test')", [("pic",), ("changed",)]
        )
    session = MagicMock()
    session.get.return_value.status_code = 200
    drive = Drive(session, "root")
    monkeypatch.setattr(gallery, "connect", lambda: drive)
    rows = [
        {"id": "root", "mimeType": FOLDER},
        {"files": [{"id": "secret", "mimeType": FOLDER, "name": "Amritsar"}]},
        {"files": [{"id": "nested", "mimeType": FOLDER, "name": "Morning"}]},
        {
            "files": [
                {
                    "id": i,
                    "mimeType": "image/jpeg",
                    "size": "4096",
                    "md5Checksum": rev,
                    "imageMediaMetadata": {"time": "2026:12:03 09:15:00"},
                    "createdTime": "2026-12-14T00:00:00Z",
                }
                for i, rev in [("pic", "rev"), ("changed", "new"), ("missing", "rev")]
            ]
        },
    ]
    session.get.return_value.__enter__.return_value.json.side_effect = rows
    with TestClient(app, client=("127.0.0.1", 1234)) as client:
        assert client.get("/api/photos/details").status_code == 401
        result = client.get(
            "/api/photos/details", headers={"Authorization": "Bearer " + key}
        )
        assert result.status_code == 200
        (info,) = result.json().values()
        assert info["size"] == 4096
        assert info["date"] == "2026-12-03T09:15:00"
        assert [name for _, name in info["folders"]] == ["Amritsar", "Morning"]
        assert "secret" not in result.text and "nested" not in result.text
