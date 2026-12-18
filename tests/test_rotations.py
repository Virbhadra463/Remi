from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from api import vision
from api.drive import Item
from api.index_store import Face, fail, plan, save, writer


def test_rotate(monkeypatch: pytest.MonkeyPatch) -> None:
    engine = vision.OpenCVFaces.__new__(vision.OpenCVFaces)
    engine.thumbnails = False
    engine.rotations = True
    engine.detector = Mock()
    engine.detector.detect.side_effect = [
        (None, np.array([[10, 20, 20, 30, 0.9]])),
        (None, np.array([[20, 70, 30, 20, 0.99], [60, 10, 20, 10, 0.92]])),
        (None, None),
        (None, None),
    ]
    monkeypatch.setattr(
        vision, "decode", lambda _: np.zeros((100, 100, 3), dtype=np.uint8)
    )
    monkeypatch.setattr(engine, "embedding", lambda *_: b"face")
    result = engine.extract(b"test")
    assert len(result) == 2
    assert result[0].score == 0.99
    assert result[0].box == pytest.approx((0.1, 0.2, 0.3, 0.5))
    assert result[1].box == pytest.approx((0.8, 0.6, 0.9, 0.8))


def test_upgrade_once(tmp_path: Path) -> None:
    items = [Item(id="pic", mimeType="image/jpeg", md5Checksum="abc")]
    old = Face((0, 0, 1, 1), 0.9, b"test")
    with writer(tmp_path / "index") as db:
        plan(db, items, "v1", 50, False)
        save(db, "pic", [old])
        assert plan(db, items, "v1", 50, False) == ([], 1)
        assert plan(db, items, "v1", 50, False, revisit=True) == (["pic"], 0)
        fail(db, "pic", "download_failed")
        assert db.execute("select count(*) from faces").fetchone() == (1,)
        assert plan(db, items, "v1", 50, False, retry=True)[0] == ["pic"]
        save(db, "pic", [old, old], rotated=True)
        assert db.execute("select count(*) from faces").fetchone() == (2,)
        assert plan(db, items, "v1", 50, False, revisit=True) == ([], 1)
