from io import BytesIO
from pathlib import Path
from unittest.mock import Mock, patch

import numpy as np
import pytest
from PIL import Image

from api.decoding import decode
from api.drive import Inventory, Item
from api.index_store import IndexStateError, pending, retryable, writer
from api.indexing import ImageError, run


def test_heic() -> None:
    buf = BytesIO()
    Image.new("RGB", (96, 64), "red").save(buf, format="HEIF")
    bgr = decode(buf.getvalue())
    assert bgr.shape == (64, 96, 3) and bgr[0, 0, 2] > 200 and bgr[0, 0, 0] < 30


def test_raw_fallback() -> None:
    with patch("rawpy.imread") as load:
        raw = load.return_value.__enter__.return_value
        raw.sizes.width, raw.sizes.height = 3000, 2000
        raw.postprocess.return_value = np.zeros((1000, 1500, 3), dtype=np.uint8)
        assert decode(b"II*\x00").shape == (853, 1280, 3)
        raw.postprocess.assert_called_once_with(
            half_size=True, use_camera_wb=True, output_bps=8
        )
    with pytest.raises(ImageError, match="decode_failed"):
        decode(b"not an image")


@pytest.mark.parametrize("failures", [31, 49])
def test_recover_saved_batch_only(tmp_path: Path, failures: int) -> None:
    path = tmp_path / "test.sqlite"
    with writer(path) as db, db:
        db.execute("INSERT INTO photos VALUES('0','v','model')")
        db.executemany(
            "INSERT INTO batch VALUES(?,'v','model',?)",
            (
                (str(n), "ok" if n == 0 else "invalid_image" if n <= failures else None)
                for n in range(50)
            ),
        )
    source = Mock()
    source.scan.return_value = Inventory(
        1,
        1,
        tuple(
            Item(id=str(n), mimeType="image/heic", md5Checksum="v") for n in range(52)
        ),
    )
    engine = Mock(version="model")
    engine.extract.return_value = []
    with pytest.raises(IndexStateError, match="consent_required"):
        run(path, source, engine, consent=False, retry=True)
    source.scan.assert_not_called()
    result = run(path, source, engine, consent=True, retry=True)
    assert result.indexed == 49
    assert [c.args[0] for c in source.read_photo.call_args_list] == [
        str(n) for n in range(1, 50)
    ]
    with writer(path) as db:
        assert retryable(db) == pending(db) == 0
        assert db.execute("SELECT count(*) FROM photos").fetchone() == (50,)
