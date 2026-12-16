"""Synthetic inference smoke check. Requires the pinned model files."""

from io import BytesIO

import numpy as np
from PIL import Image

from api.vision import OpenCVFaces


def main() -> None:
    engine = OpenCVFaces(thumbnails=True)
    buf = BytesIO()
    Image.new("RGB", (513, 387), "white").save(buf, "JPEG")
    assert engine.extract(buf.getvalue()) == []
    assert engine.thumbnail
    with Image.open(BytesIO(engine.thumbnail)) as small:
        assert small.format == "JPEG" and max(small.size) == 480
    landmarks = np.array(
        [0, 0, 112, 112, 38, 52, 74, 52, 56, 72, 42, 92, 71, 92, 1], dtype=np.float32
    )
    vector = engine.embedding(np.zeros((112, 112, 3), dtype=np.uint8), landmarks)
    values = np.frombuffer(vector, dtype="<f4")
    assert values.shape == (128,) and np.isclose(np.linalg.norm(values), 1.0)
    print("PASS synthetic YuNet and SFace inference")


if __name__ == "__main__":
    main()
