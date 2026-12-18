from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest

from api.drive import Inventory, Item
from api.index_store import Clothing, Face, IndexStateError, writer
from api.indexing import ImageError, run


def test_outfit_upgrade(tmp_path: Path) -> None:
    path = tmp_path / "local"
    src = Mock()
    items = tuple(
        Item(id=str(i), mimeType="image/jpeg", md5Checksum="v1") for i in range(2)
    )
    src.scan.return_value = Inventory(1, 1, items)
    engine = Mock(version="test", rotations=True)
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
