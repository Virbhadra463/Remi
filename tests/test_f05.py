from pathlib import Path
from unittest.mock import MagicMock

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import search_routes
from api.drive import Capture, Inventory, Item
from api.index_store import Face, writer
from api.main import app
from api.search import Review, rank


def vector(x: float, sign: int = 1) -> bytes:
    v = np.zeros(128, dtype="<f4")
    v[:2] = [x, sign * np.sqrt(1 - x * x)]
    return v.tobytes()


class Engine:
    version = "test"

    def extract(self, data: bytes) -> list[Face]:
        return [Face((0, 0, 1, 1), 1, vector(1))]


@pytest.fixture
def index(tmp_path: Path) -> Path:
    path = tmp_path / "test.sqlite"
    with writer(path) as db, db:
        for photo in ["group", "similar", "uncertain", "covered", "distant"]:
            db.execute("INSERT INTO photos VALUES(?,?,?)", (photo, "checksum", "test"))
        for photo, x, v in [
            ("group", 0.1, vector(0.8)),
            ("group", 0.65, vector(0.56, -1)),
            ("similar", 0, vector(0.52)),
            ("uncertain", 0, vector(0.31)),
        ]:
            db.execute(
                "INSERT INTO faces VALUES(?,?,?,?,?,?,?)",
                (photo, x, 0.1, x + 0.25, 0.5, 0.9, v),
            )
    return path


def test_bulk_confirmation_is_reversible(index: Path) -> None:
    with writer(index) as db, db:
        for i in range(261):
            photo = str(i)
            db.execute("INSERT INTO photos VALUES(?,?,?)", (photo, "checksum", "test"))
            db.execute(
                "INSERT INTO faces VALUES(?,?,?,?,?,?,?)",
                (photo, 0, 0, 1, 1, 0.99, vector(0.5)),
            )
    state = Review(vector(1))

    def results() -> dict[str, str]:
        return {m.photo: m.kind for m in rank(index, "test", state.reference, state)}

    initial = results()
    assert list(initial.values()).count("match") == 263
    state.history.append((rank(index, "test", state.reference, state)[0], True))
    promoted = results()
    assert promoted["group"] == "confirmed"
    assert list(promoted.values()).count("auto") == 262
    assert promoted["uncertain"] == "match"
    correction = next(
        m for m in rank(index, "test", state.reference, state) if m.kind == "auto"
    )
    state.history.append((correction, False))
    assert "auto" not in results().values()
    state.history.pop()
    assert results() == promoted
    state.history.clear()
    assert results() == initial


def test_reweight_specific_face(index: Path) -> None:
    state = Review(vector(1))

    def results() -> list[tuple[str, float, str]]:
        return [
            (m.photo, m.score, m.kind)
            for m in rank(index, "test", state.reference, state)
        ]

    initial = results()
    candidate = rank(index, "test", state.reference, state)[0]
    assert candidate.box == (0.1, 0.1, 0.35, 0.5)
    assert initial[-1][2] == "possible"
    state.history.append((candidate, True))
    yes = results()
    assert yes[0][2] == "confirmed"
    assert yes[1][1] > initial[1][1] and yes[-1][2] == "match"
    state.history[:] = [(candidate, False)]
    no = results()
    assert no[1][1] < initial[1][1]
    second = rank(index, "test", state.reference, state)[0]
    assert second.photo == "group" and second.box and second.box[0] == 0.65
    assert second.key != candidate.key
    with writer(index) as db, db:
        db.execute("UPDATE photos SET checksum='changed' WHERE id='group'")
    assert results() == initial


def test_review_api(index: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    svc = search_routes.SearchService(index, Engine())
    monkeypatch.setattr(search_routes, "service", svc)
    monkeypatch.setenv("REMI_SEARCH_KEYS", "a" * 32 + "," + "b" * 32)
    drive = MagicMock()
    drive.scan.return_value = Inventory(
        1,
        1,
        tuple(
            Item(
                id=k,
                mimeType="image/jpeg",
                md5Checksum="checksum",
                imageMediaMetadata=Capture(time="2026:01:01 12:" + stamp),
            )
            for k, stamp in [
                ("group", "00:00"),
                ("covered", "01:30"),
                ("distant", "01:31"),
            ]
        ),
    )
    monkeypatch.setattr(search_routes, "connect", lambda: drive)
    base = "/api/search"
    a = {
        "Authorization": "Bearer " + "a" * 32,
        "Content-Type": "image/jpeg",
        "X-Face-Consent": "yes",
    }
    b = {**a, "Authorization": "Bearer " + "b" * 32}
    with TestClient(app, client=("127.0.0.1", 3011)) as client:
        initial = client.post(base, headers=a, content=b"selfie").json()
        second = client.post(base, headers=b, content=b"selfie").json()
        del a["Content-Type"], b["Content-Type"]
        assert client.post(base + "/nearby", headers=a).status_code == 409
        drive.scan.assert_not_called()

        def vote(answer: str, key: str = initial[0]["review_key"]) -> dict[str, str]:
            return {"answer": answer, "review_key": key}

        assert (
            client.post(base + "/review", headers=b, json=vote("yes")).status_code
            == 409
        )
        assert (
            client.post(base + "/review", headers=a, json=vote("skip")).json()
            == initial
        )
        assert (
            client.post(base + "/review", headers=a, json=vote("yes")).json()[0]["kind"]
            == "confirmed"
        )
        assert client.get(base, headers=b).json() == second
        assert (
            client.post(base + "/review", headers=a, json=vote("no")).status_code == 409
        )
        assert (
            client.post(base + "/review", headers=a, json=vote("undo")).json()
            == initial
        )
        client.post(base + "/review", headers=a, json=vote("yes"))
        nearby = client.post(base + "/nearby", headers=a).json()
        extras = [m for m in nearby if m["kind"] == "nearby"]
        assert (
            len(extras) == 1 and extras[0]["delta"] == 90 and extras[0]["box"] is None
        )
        manual = client.post(
            base + "/review", headers=a, json=vote("yes", extras[0]["review_key"])
        ).json()
        assert sum(m["kind"] == "confirmed" for m in manual) == 2
        assert not any(m["kind"] == "nearby" for m in manual)
        client.delete(base, headers=a)
        assert (
            client.post(base + "/review", headers=a, json=vote("yes")).status_code
            == 404
        )
        assert len(svc.references) == 1
        client.post(base, headers={**a, "Content-Type": "image/jpeg"}, content=b"fresh")
        assert (
            client.post(base + "/review", headers=a, json=vote("yes")).status_code
            == 409
        )
        drive.scan.assert_called_once()
