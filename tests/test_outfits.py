from pathlib import Path
from threading import Event
from unittest.mock import Mock

import numpy as np
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from api import search_routes
from api.drive import Capture, Inventory, Item
from api.index_store import Clothing, Face, IndexStateError, plan, save, writer
from api.indexing import ImageError, run
from api.search import Review, rank


def test_outfit_upgrade(tmp_path: Path) -> None:
    path = tmp_path / "local"
    src = Mock()
    items = tuple(
        Item(id=str(i), mimeType="image/jpeg", md5Checksum="v1") for i in range(2)
    )
    src.scan.return_value = Inventory(1, 1, items)
    engine = Mock(version="test", rotations=False)
    engine.extract.return_value = [Face((0, 0, 1, 1), 1, b"saved")]
    read = Mock(return_value=[Clothing((0, 0, 1, 1), 0, b"data")])
    with pytest.raises(IndexStateError, match="outfit_consent"):
        run(path, src, engine, consent=True, clothing=read)
    src.scan.assert_not_called()
    run(path, src, engine, consent=True)
    pause = Event()
    pause.set()
    run(
        path, src, engine, consent=True, clothing=read, outfit_consent=True, pause=pause
    )
    with pytest.raises(IndexStateError, match="saved_outfit"):
        run(path, src, engine, consent=True, resume=True)
    read.side_effect = [read.return_value, ImageError("failed")]
    result = run(
        path, src, engine, consent=True, clothing=read, outfit_consent=True, resume=True
    )
    assert result.failed == result.outfits == 1
    read.side_effect = None
    read.return_value = []
    assert (
        run(
            path,
            src,
            engine,
            consent=True,
            clothing=read,
            outfit_consent=True,
            retry=True,
        ).indexed
        == 1
    )
    assert (
        run(path, src, engine, consent=True, clothing=read, outfit_consent=True).skipped
        == 2
    )
    assert engine.extract.call_count == 2
    with writer(path) as db:
        assert db.execute("SELECT vector FROM faces").fetchall() == [(b"saved",)] * 2
        assert db.execute("SELECT count(*) FROM outfits").fetchone() == (1,)
    items[0].md5Checksum = "v2"
    assert run(path, src, engine, consent=True).indexed == 1
    with writer(path) as db:
        assert db.execute("SELECT count(*) FROM outfits").fetchone() == (0,)


def test_outfit_search(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    path = tmp_path / "album"
    face = np.eye(1, 128, dtype="<f4").tobytes()
    other = np.eye(1, 128, k=1, dtype="<f4").tobytes()
    box = (0.4, 0.05, 0.6, 0.2)
    vec = np.zeros(768, dtype="<f2")
    vec[[0, 512, 640]] = 1
    body = (0.1, 0.01, 0.9, 0.95)
    items = [
        Item(
            id=name,
            md5Checksum="a",
            mimeType="image/jpeg",
            imageMediaMetadata=Capture(time="2026:01:01 10:00:00"),
        )
        for name in (
            "anchor",
            "back",
            "conflict",
            "nextday",
            "different",
            "group",
            "otherbody",
        )
    ]
    with writer(path) as db:
        plan(db, items, "test", None, False, outfits=True)
        for item in items:
            faces = []
            if item.id in ("anchor", "conflict", "group"):
                faces.append(Face(box, 0.99, face if item.id == "anchor" else other))
            if item.id == "group":
                faces.append(Face((0, 0.02, 0.08, 0.15), 0.97, other))
            if item.id == "otherbody":
                faces.append(Face((0, 0.02, 0.04, 0.10), 0.98, other))
                body = (0.35, 0.01, 0.95, 0.95)
            if item.id == "nextday":
                assert item.imageMediaMetadata
                item.imageMediaMetadata.time = "2026:01:02 10:00:00"
            clothes = Clothing(
                body, 0, (np.roll(vec, 1) if item.id == "different" else vec).tobytes()
            )
            save(db, item.id, faces, clothing=[clothes], item=item)
    assert [m.photo for m in rank(path, "test", face)] == ["anchor"]
    engine = Mock(version="test")
    engine.extract.return_value = [Face(box, 0.99, face)]
    monkeypatch.setattr(
        search_routes, "service", search_routes.SearchService(path, engine)
    )
    app = FastAPI()
    app.include_router(search_routes.router)
    app.dependency_overrides[search_routes.owner] = lambda: b"private"
    with TestClient(app) as client:
        route = "/api/search"
        assert client.get(route + "/outfits").json() == {"available": True}
        client.headers.update({"Content-Type": "image/jpeg", "X-Face-Consent": "yes"})
        assert len(client.post(route, content=b"test").json()) == 1
        client.headers["X-Outfit-Consent"] = "yes"
        hits = client.post(route, content=b"test").json()
        assert [hit["kind"] for hit in hits] == ["match", "outfit", "outfit"]
        assert all("vector" not in hit and "embedding" not in hit for hit in hits)
        assert client.delete(route).status_code == 204
        assert client.get(route).status_code == 404
    review = Review(face, outfits=True)
    results = rank(path, "test", face, review)
    assert [(m.photo, m.kind) for m in results] == [
        ("anchor", "match"),
        ("back", "outfit"),
        ("otherbody", "outfit"),
    ]
    assert results[1].embedding is None
    review.history.append((results[1], False))
    assert "back" not in [m.photo for m in rank(path, "test", face, review)]
    review.history = [(results[0], False)]
    assert rank(path, "test", face, review) == []
    review.history = [(results[1], True)]
    confirmed = rank(path, "test", face, review)[0]
    assert confirmed.kind == "confirmed" and confirmed.box is None
    with writer(path) as db:
        db.execute("DROP TABLE outfits")
    assert len(rank(path, "test", face, Review(face, outfits=True))) == 1
