"""Explicit non-trip benchmark. Never accesses the album."""

from hashlib import sha256
from time import perf_counter

import cv2
import numpy as np
import requests

from api.clothing import Outfits


def main() -> None:
    cv2.setNumThreads(2)
    response = requests.get(
        "https://raw.githubusercontent.com/opencv/opencv/master/samples/data/basketball1.png",
        timeout=30,
    )
    response.raise_for_status()
    if (
        sha256(response.content).hexdigest()
        != "ba06f6701f7260998b430c39b6557f775497e6ce7b1a74f0b7ea6af371bf54a6"
    ):
        raise ValueError("fixture_changed")
    image = cv2.imdecode(np.frombuffer(response.content, np.uint8), cv2.IMREAD_COLOR)
    assert image is not None
    frame = np.asarray(image, dtype=np.uint8)
    engine = Outfits()
    start = perf_counter()
    for turns in range(4):
        found = engine.extract(np.rot90(frame, turns).copy())
        assert found and all(len(p.vector) == 1536 for p in found)
        print("people", len(found))
    print("CPU seconds per image (elapsed)", round((perf_counter() - start) / 4, 3))


if __name__ == "__main__":
    main()
