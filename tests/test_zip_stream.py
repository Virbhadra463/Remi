from io import BytesIO
from threading import Event, Lock
from unittest.mock import MagicMock
from zipfile import ZipFile

import pytest

from api import downloads
from api.drive import DriveError, Item


def test_parallel_window_and_order(monkeypatch: pytest.MonkeyPatch) -> None:
    first = Event()
    release = Event()
    lock = Lock()
    calls: list[str] = []
    clients: list[MagicMock] = []

    def make() -> MagicMock:
        client = MagicMock()
        clients.append(client)

        def check(key: str, rev: str) -> Item:
            assert rev == "rev"
            if key == "4":
                raise DriveError("private")
            return Item(id=key, mimeType="image/jpeg", name="photo.jpg", size=1)

        def read(key: str) -> bytes:
            with lock:
                calls.append(key)
                if len(calls) == 4:
                    first.set()
            assert first.wait(5)
            if key == "0":
                assert release.wait(5)
            elif key == "2":
                release.set()
            return key.encode()

        client.authorize_photo.side_effect = check
        client.read_photo.side_effect = read
        return client

    monkeypatch.setattr(downloads, "connect", make)
    rows = [(str(i), "rev") for i in range(9)]
    stream = downloads.archive(rows)
    header = next(stream)
    assert sorted(calls) == list("0123")
    assert len(clients) == 4
    with ZipFile(BytesIO(header + b"".join(stream))) as z:
        assert z.comment == b"Remi missing=1"
        assert z.read("Unavailable.txt").endswith(b"\n5")
        assert [z.read(n) for n in z.namelist()[:-1]] == [
            bytes([x]) for x in b"01235678"
        ]
        assert z.namelist()[:2] == ["photo.jpg", "photo (2).jpg"]
    for client in clients:
        client.session.close.assert_called_once()


def test_cancel_and_large_files(monkeypatch: pytest.MonkeyPatch) -> None:
    clients = []
    closed = Event()
    lock = Lock()
    count = 0

    def finish() -> None:
        nonlocal count
        with lock:
            count += 1
            if count == 4:
                closed.set()

    def make() -> MagicMock:
        client = MagicMock()
        clients.append(client)
        client.authorize_photo.return_value = Item(
            id="large", mimeType="image/jpeg", size=downloads.PREFETCH_BYTES + 1
        )
        client.read_photo.return_value = b"data"
        client.session.close.side_effect = finish
        return client

    monkeypatch.setattr(downloads, "connect", make)
    stream = downloads.archive([(str(i), "rev") for i in range(100)])
    next(stream)
    assert sum(c.read_photo.call_count for c in clients) == 1
    stream.close()
    assert closed.wait(5)
    assert len(clients) == 4
    assert sum(c.read_photo.call_count for c in clients) == 1


def test_busy_pool_and_small_writes(monkeypatch: pytest.MonkeyPatch) -> None:
    drive = MagicMock()
    drive.authorize_photo.return_value = Item(
        id="file", name="data.jpg", mimeType="image/jpeg", size=800000
    )
    drive.read_photo.return_value = b"x" * 800000
    monkeypatch.setattr(downloads, "connect", lambda: drive)
    capacity = MagicMock()
    capacity.acquire.return_value = False
    monkeypatch.setattr(downloads, "_capacity", capacity)
    chunks = list(downloads.archive([("file", "rev")]))
    assert max(map(len, chunks)) <= 256 * 1024
    with ZipFile(BytesIO(b"".join(chunks))) as z:
        assert z.read("data.jpg") == drive.read_photo.return_value
    capacity.release.assert_not_called()
