from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from api import search_routes
from api.index_store import Face, writer
from api.main import app
from api.search import SearchError, rank, reference


def vector(x: float, y: float) -> bytes:
    v = np.zeros(128, dtype="<f4")
    v[:2] = [x, y]
    return v.tobytes()


class Engine:
    version = "test"
    calls = 0

    def extract(self, data: bytes) -> list[Face]:
        self.calls += 1
        return [
            Face((0, 0, 1, 1), 1, vector(1, 0) if b == 65 else vector(0, 1))
            for b in data
            if b in (65, 66)
        ]


def seed(path: Path) -> None:
    with writer(path) as db, db:
        for photo, model in [
            ("private_one", "test"),
            ("private_two", "test"),
            ("old", "old"),
        ]:
            db.execute("INSERT INTO photos VALUES(?,?,?)", (photo, "rev", model))
        for photo, x, v in [
            ("private_one", 0, vector(0.8, 0.6)),
            ("private_one", 0.5, vector(1, 0)),
            ("private_two", 0, vector(0.6, 0.8)),
            ("old", 0, vector(1, 0)),
        ]:
            db.execute("INSERT INTO faces VALUES(?,?,0,1,1,1,?)", (photo, x, v))


def test_ranking(tmp_path: Path) -> None:
    path = tmp_path / "index.sqlite"
    seed(path)
    hits = rank(path, "test", vector(1, 0))
    assert [h.photo for h in hits] == ["private_one", "private_two"]
    assert hits[0].box == (0.5, 0, 1, 1)
    assert hits[0].score == 1
    assert rank(path, "test", vector(-1, 0)) == []
    with pytest.raises(SearchError, match="invalid_embedding"):
        rank(path, "test", b"short")
    engine = Engine()
    with pytest.raises(SearchError, match="consent_required"):
        reference(engine, b"A", consent=False)
    assert engine.calls == 0


def test_private_search(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "index.sqlite"
    seed(path)
    engine = Engine()
    svc = search_routes.SearchService(path, engine)
    monkeypatch.setattr(search_routes, "service", svc)
    monkeypatch.setenv("REMI_SEARCH_KEYS", "a" * 32 + "," + "b" * 32)
    url = "/api/search"
    a = {"Authorization": "Bearer " + "a" * 32, "Content-Type": "image/jpeg"}
    b = {**a, "Authorization": "Bearer " + "b" * 32, "X-Face-Consent": "yes"}
    with TestClient(app) as outside:
        assert outside.get(url, headers=a).status_code == 403
    with TestClient(app, client=("127.0.0.1", 3030)) as client:
        assert client.get(url).status_code == 401
        assert client.post(url, content=b"A", headers=a).status_code == 403
        a["X-Face-Consent"] = "yes"
        monkeypatch.setattr(search_routes, "MAX_SELFIE", 4)
        assert client.post(url, content=b"AAAAA", headers=a).status_code == 413
        assert not engine.calls
        for raw, error in [
            (b"", "empty_selfie"),
            (b"X", "no_face"),
            (b"AB", "multiple_faces"),
        ]:
            assert client.post(url, content=raw, headers=a).json()["detail"] == error
        assert not svc.references
        first = client.post(url, content=b"A", headers=a)
        assert first.status_code == 200 and len(first.json()) == 2
        assert first.headers["cache-control"] == "no-store"
        assert "private_one" not in first.text
        assert client.get(url, headers=b).status_code == 404
        second = client.post(url, content=b"B", headers=b)
        assert second.status_code == 200
        assert second.json()[0]["photo_key"] != first.json()[1]["photo_key"]
        assert len(svc.references) == 2
        assert client.delete(url, headers=a).status_code == 204
        assert client.get(url, headers=a).status_code == 404
        assert client.get(url, headers=b).json() == second.json()
        assert client.delete(url, headers=b).status_code == 204
        assert not svc.references


def test_desktop_preview(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import tkinter as tk
    from tkinter import filedialog, messagebox
    from unittest.mock import Mock

    from scripts import try_selfie

    path = tmp_path / "index.sqlite"
    seed(path)
    sample = tmp_path / "synthetic.jpg"
    sample.write_bytes(b"A")
    engine = Engine()
    svc = search_routes.SearchService(path, engine)
    monkeypatch.setattr(try_selfie, "service", svc)
    monkeypatch.setattr(tk, "Tk", Mock())
    picker = Mock(return_value=str(sample))
    monkeypatch.setattr(filedialog, "askopenfilename", picker)
    monkeypatch.setattr(messagebox, "askyesno", Mock(side_effect=[False, True]))
    notice = Mock()
    monkeypatch.setattr(messagebox, "showinfo", notice)
    try_selfie.main()
    picker.assert_not_called()
    try_selfie.main()
    assert "Candidate photos: 2" in notice.call_args.args[1]
    assert not svc.references
