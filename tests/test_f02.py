import sqlite3
from pathlib import Path
from threading import Barrier, Event

import pytest

from api.drive import DriveError, Inventory, Item
from api.index_store import Face, IndexStateError, pending, writer
from api.indexing import Progress, run


class FakeDrive:
    def __init__(self, count: int):
        self.items = {str(i): "revision1" for i in range(count)}
        self.downloads: list[str] = []
        self.scans = 0
        self.broken: set[str] = set()

    def scan(self) -> Inventory:
        self.scans += 1
        return Inventory(
            1,
            1,
            tuple(
                Item(id=k, md5Checksum=v, mimeType="image/jpeg")
                for k, v in self.items.items()
            ),
        )

    def read_photo(self, file_id: str) -> bytes:
        self.downloads.append(file_id)
        if file_id in self.broken:
            raise DriveError("access_denied")
        return file_id.encode()


class Detector:
    version = "test"

    def __init__(self) -> None:
        self.calls = 0

    def extract(self, data: bytes) -> list[Face]:
        self.calls += 1
        return [] if data == b"0" else [Face((0, 0, 1, 1), 0.95, b"vector")]


def test_incremental(tmp_path: Path) -> None:
    path = tmp_path / "index.sqlite"
    source = FakeDrive(100)
    model = Detector()
    assert run(path, source, model, consent=True, limit=None).indexed == 100
    source.items.update(FakeDrive(107).items)
    assert source.scans == 1
    result = run(path, source, model, consent=True)
    assert (result.indexed, result.skipped, model.calls) == (7, 100, 107)
    assert source.downloads == list(source.items)
    assert run(path, source, model, consent=True).scheduled == 0
    source.items["1"] = "revision2"
    del source.items["2"]
    assert run(path, source, model, consent=True).indexed == 1
    with writer(path) as db:
        assert db.execute("SELECT count(*) FROM faces").fetchone() == (105,)
        assert db.execute("SELECT checksum FROM photos WHERE id='1'").fetchone() == (
            "revision2",
        )
        assert db.execute("SELECT vector FROM faces LIMIT 1").fetchone() == (b"vector",)


def test_manual_only(tmp_path: Path) -> None:
    path = tmp_path / "index.sqlite"
    source = FakeDrive(4)
    model = Detector()
    with pytest.raises(IndexStateError, match="consent_required"):
        run(path, source, model, consent=False)
    with writer(path), pytest.raises(IndexStateError, match="already_running"):
        run(path, source, model, consent=True)
    assert source.scans == model.calls == 0
    pause = Event()

    def stop(p: Progress) -> None:
        if p.indexed == 1:
            pause.set()

    assert (
        run(path, source, model, consent=True, report=stop, pause=pause).state
        == "paused"
    )
    with writer(path) as db:
        assert pending(db) == 3
    source.items["4"] = "new"
    source.items["1"] = "changed"
    del source.items["2"]
    with pytest.raises(IndexStateError, match="resume_required"):
        run(path, source, model, consent=True)
    assert source.scans == 1
    run(path, source, model, consent=True, resume=True)
    assert source.downloads == ["0", "3"]
    run(path, source, model, consent=True)
    assert source.downloads == ["0", "3", "1", "4"]


def test_interruption_and_retry(tmp_path: Path) -> None:
    source = FakeDrive(3)
    model = Detector()
    path = tmp_path / "index.sqlite"

    def crash(p: Progress) -> None:
        if p.indexed == 1:
            raise RuntimeError

    with pytest.raises(RuntimeError):
        run(path, source, model, consent=True, report=crash)
    source.broken.add("1")
    assert run(path, source, model, consent=True, resume=True).failed == 1
    source.broken.clear()
    assert run(path, source, model, consent=True).indexed == 1
    assert source.downloads == ["0", "1", "2", "1"]


def test_atomic_failure(tmp_path: Path) -> None:
    source = FakeDrive(1)
    path = tmp_path / "index.sqlite"
    with writer(path) as db:
        db.execute(
            "CREATE TRIGGER stop BEFORE UPDATE ON batch BEGIN SELECT RAISE(ABORT,'stop'); END"
        )
    with pytest.raises(sqlite3.IntegrityError):
        run(path, source, Detector(), consent=True)
    with writer(path) as db:
        assert db.execute("SELECT count(*) FROM photos").fetchone() == (0,)
        assert pending(db) == 1


def test_parallel_resume(tmp_path: Path) -> None:
    path = tmp_path / "parallel.sqlite"
    pause = Event()
    together = Barrier(2, timeout=5)

    class Concurrent(FakeDrive):
        def read_photo(self, file_id: str) -> bytes:
            if file_id in {"0", "1"} and not together.broken:
                together.wait()
            return super().read_photo(file_id)

    source = Concurrent(8)
    model = Detector()

    def stop(progress: Progress) -> None:
        if progress.indexed:
            pause.set()

    result = run(
        path,
        source,
        model,
        consent=True,
        extra_readers=[source.read_photo],
        pause=pause,
        report=stop,
    )
    assert result.state == "paused" and sorted(source.downloads) == ["0", "1"]
    assert model.calls == 1
    with writer(path) as db:
        assert pending(db) == 7
    together.abort()
    source.downloads.clear()
    source.broken.add("3")
    source.items["8"] = "new"
    result = run(
        path,
        source,
        model,
        consent=True,
        extra_readers=[source.read_photo] * 3,
        resume=True,
    )
    assert sorted(source.downloads) == list("1234567")
    assert (result.indexed, result.failed) == (6, 1)
    source.broken.clear()
    source.downloads.clear()
    result = run(
        path, source, model, consent=True, extra_readers=[source.read_photo], retry=True
    )
    assert source.downloads == ["3"] and result.indexed == 1
    assert (
        run(
            path, source, model, consent=True, extra_readers=[source.read_photo]
        ).indexed
        == 1
    )
    assert source.downloads == ["3", "8"]


def test_parallel_limits(tmp_path: Path) -> None:
    path = tmp_path / "bounded.sqlite"
    source = FakeDrive(5)
    with pytest.raises(IndexStateError, match="too_many_readers"):
        run(
            path,
            source,
            Detector(),
            consent=True,
            extra_readers=[source.read_photo] * 4,
        )
    assert source.scans == 0
    source.items["1"] = ""
    result = run(
        path, source, Detector(), consent=True, extra_readers=[source.read_photo] * 3
    )
    assert sorted(source.downloads) == list("0234")
    assert (result.failed, result.indexed) == (1, 4)
