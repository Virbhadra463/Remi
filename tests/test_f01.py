import hashlib
import io
import json
from pathlib import Path
from threading import Event
from unittest.mock import Mock, patch

import pytest
import requests
from google.oauth2.service_account import Credentials
from PIL import Image

from api import check_drive
from api.drive import FILES, FOLDER, Drive, DriveError, check_one

ROOT = {"id": "root", "mimeType": FOLDER}
PHOTO = {"id": "photo", "mimeType": "image/png"}


def reply(body: object, status: int = 200) -> requests.Response:
    response = requests.Response()
    response.status_code = status
    response._content = body if isinstance(body, bytes) else json.dumps(body).encode()
    response.raw = io.BytesIO(response.content)
    return response


def reader(*responses: requests.Response) -> tuple[Drive, Mock]:
    session = Mock(spec=requests.Session)
    session.get.side_effect = responses
    return Drive(session, "root"), session.get


def test_success_after_retry_signals_pressure() -> None:
    response = reply(ROOT)
    response.raw = Mock()
    response.raw.retries.history = (429,)
    drive, _ = reader(response, reply({"files": []}))
    drive.retry_signal = Event()
    drive.scan()
    assert drive.retry_signal.is_set()


def test_scan_and_retrieve() -> None:
    memory = io.BytesIO()
    Image.new("RGB", (3, 2)).save(memory, "PNG")
    data = memory.getvalue()
    photo = {
        **PHOTO,
        "size": str(len(data)),
        "md5Checksum": hashlib.md5(data, usedforsecurity=False).hexdigest(),
    }
    child = {"id": "child", "mimeType": FOLDER}
    drive, get = reader(
        reply(ROOT),
        reply({"files": [], "nextPageToken": "next"}),
        reply(
            {
                "files": [
                    child,
                    child,
                    {"id": "link", "mimeType": "application/vnd.google-apps.shortcut"},
                    {**PHOTO, "id": "deleted", "trashed": True},
                ]
            }
        ),
        reply({"files": [ROOT, photo, photo]}),
        reply(data),
    )
    assert check_one(drive) == {"folders": 2, "pages": 3, "images": 1, "verified": 1}
    calls = get.call_args_list
    assert calls[0].args == (FILES + "/root",)
    assert calls[2].kwargs["params"]["pageToken"] == "next"
    assert calls[3].kwargs["params"]["q"] == "'child' in parents and trashed = false"
    assert "pageToken" not in calls[3].kwargs["params"]
    assert calls[4].args == (FILES + "/photo",)
    assert calls[4].kwargs["params"] == {"alt": "media"}
    with pytest.raises(DriveError, match="outside_scan"):
        drive.read_photo("link")
    assert len(calls) == 5


@pytest.mark.parametrize(
    ("status", "code"),
    [
        (401, "authentication_failed"),
        (403, "access_denied"),
        (404, "missing_or_inaccessible"),
        (429, "rate_limited"),
    ],
)
def test_denial(status: int, code: str) -> None:
    drive, _ = reader(reply({"private": "secret"}, status))
    with pytest.raises(DriveError) as exc:
        drive.scan()
    assert str(exc.value) == code


def test_failed_rescan_blocks_download() -> None:
    drive, _ = reader(
        reply(ROOT),
        reply({"files": [PHOTO]}),
        reply(ROOT),
        reply({"files": [PHOTO], "incompleteSearch": True}),
    )
    drive.scan()
    with pytest.raises(DriveError, match="incomplete_search"):
        drive.scan()
    with pytest.raises(DriveError, match="outside_scan"):
        drive.read_photo("photo")


def test_loop() -> None:
    page = {"files": [], "nextPageToken": "same"}
    drive, _ = reader(reply(ROOT), reply(page), reply(page))
    with pytest.raises(DriveError, match="repeated_page_token"):
        drive.scan()


@pytest.mark.parametrize(
    ("fields", "error"),
    [
        ({"md5Checksum": "bad"}, "content_changed"),
        ({"size": "3"}, "size_mismatch"),
        ({}, "invalid_image"),
    ],
)
def test_bad_media(fields: dict[str, str], error: str) -> None:
    drive, _ = reader(
        reply(ROOT), reply({"files": [{**PHOTO, **fields}]}), reply(b"invalid")
    )
    with pytest.raises(DriveError, match=error):
        check_one(drive)


def test_private_configuration(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(check_drive, "ROOT", tmp_path)
    monkeypatch.delenv("GOOGLE_APPLICATION_CREDENTIALS", raising=False)
    monkeypatch.delenv("GOOGLE_DRIVE_FOLDER_ID", raising=False)
    (tmp_path / ".env.local").write_text("GOOGLE_DRIVE_FOLDER_ID=private_root")
    assert check_drive.main() == 1
    assert json.loads(capsys.readouterr().out) == {"error": "credentials_missing"}
    key = tmp_path / "secrets" / "drive.json"
    key.parent.mkdir()
    key.write_text(
        json.dumps(
            {
                "type": "service_account",
                "token_uri": "https://oauth2.googleapis.com/token",
            }
        )
    )
    with (
        patch.object(Credentials, "from_service_account_info") as auth,
        patch.object(check_drive, "AuthorizedSession"),
    ):
        drive = check_drive.connect()
        assert drive.root == "private_root"
        assert auth.call_args.kwargs["scopes"] == [
            "https://www.googleapis.com/auth/drive.readonly"
        ]
    with patch.object(check_drive, "connect", side_effect=OSError("private_root")):
        assert check_drive.main() == 1
        assert json.loads(capsys.readouterr().out) == {"error": "drive_check_failed"}
