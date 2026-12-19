from io import BytesIO
from unittest.mock import MagicMock

from PIL import Image

from api.drive import Item
from tools.sync_r2 import iso_date, list_r2_objects, to_webp


def test_to_webp_resizes_and_encodes() -> None:
    buf = BytesIO()
    Image.new("RGB", (720, 480), (40, 80, 120)).save(buf, "JPEG")
    webp_bytes, w, h = to_webp(buf.getvalue())
    assert w == 360
    assert h == 240
    with Image.open(BytesIO(webp_bytes)) as img:
        assert img.format == "WEBP"
        assert img.size == (360, 240)


def test_iso_date_and_list_r2_objects() -> None:
    item = Item.model_validate(
        {
            "id": "p1",
            "mimeType": "image/jpeg",
            "imageMediaMetadata": {"time": "2026:12:18 10:20:30"},
        }
    )
    assert iso_date(item) == "2026-12-18T10:20:30"

    s3 = MagicMock()
    paginator = MagicMock()
    paginator.paginate.return_value = [
        {"Contents": [{"Key": "t/p1.webp", "ETag": '"abc123"', "Size": 1234}]}
    ]
    s3.get_paginator.return_value = paginator
    assert list_r2_objects(s3, "remi-thumbs") == {"t/p1.webp": ("abc123", 1234)}
