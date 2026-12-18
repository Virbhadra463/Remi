"""CPU-only extraction from in-memory Drive content."""

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image

from api.decoding import decode
from api.index_store import Face
from api.indexing import ImageError
from api.models import REV, paths
from api.thumbnail_store import encode

Box = tuple[float, float, float, float]


def original_box(box: Box, turns: int) -> Box:
    # Undo each counterclockwise quarter turn in normalized coordinates.
    for _ in range(turns):
        left, top, right, bottom = box
        box = (1 - bottom, left, 1 - top, right)
    return box


def overlaps(a: Box, b: Box) -> bool:
    common = max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(
        0.0, min(a[3], b[3]) - max(a[1], b[1])
    )
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - common
    return common > 0.35 * union


class OpenCVFaces:
    version = "yunet-sface-v1-" + REV

    def __init__(self, *, thumbnails: bool = False, rotations: bool = False) -> None:
        self.rotations = rotations
        self.thumbnails = thumbnails
        self.thumbnail: bytes | None = None
        detector, recognizer = paths()
        cv2.setNumThreads(2)
        self.detector = cv2.FaceDetectorYN.create(
            detector, "", (320, 320), 0.8, 0.3, 5000
        )
        self.recognizer = cv2.FaceRecognizerSF.create(recognizer, "")

    def embedding(self, image: NDArray[np.uint8], row: NDArray[np.float32]) -> bytes:
        aligned = self.recognizer.alignCrop(image, row)
        vector = np.asarray(self.recognizer.feature(aligned), dtype="<f4").reshape(-1)
        norm = float(np.linalg.norm(vector))
        if vector.size != 128 or not np.isfinite(norm) or norm <= 0:
            raise ImageError("invalid_embedding")
        return (vector / norm).astype("<f4").tobytes()

    def extract(self, data: bytes) -> list[Face]:
        self.thumbnail = None
        try:
            image = decode(data)
            candidates: list[tuple[float, Box, int, NDArray[np.float32]]] = []
            for turns in range(4 if self.rotations else 1):
                frame = np.ascontiguousarray(np.rot90(image, turns))
                h, w = frame.shape[:2]
                self.detector.setInputSize((w, h))
                _, rows = self.detector.detect(frame)
                if rows is None:
                    continue
                for row in rows:
                    x, y, width, height = map(float, row[:4])
                    box = (
                        max(0.0, x / w),
                        max(0.0, y / h),
                        min(1.0, (x + width) / w),
                        min(1.0, (y + height) / h),
                    )
                    if box[0] < box[2] and box[1] < box[3]:
                        candidates.append(
                            (
                                float(row[-1]),
                                original_box(box, turns),
                                turns,
                                row.copy(),
                            )
                        )
            result: list[Face] = []
            for score, box, turns, row in sorted(candidates, key=lambda c: -c[0]):
                if any(overlaps(box, face.box) for face in result):
                    continue
                frame = np.ascontiguousarray(np.rot90(image, turns))
                result.append(Face(box, score, self.embedding(frame, row)))
            if self.thumbnails:
                try:
                    self.thumbnail = encode(Image.fromarray(image[:, :, ::-1]))
                except (OSError, ValueError):
                    # A preview failure must not turn successful recognition into a retry.
                    pass
            return result
        except (ValueError, cv2.error):
            raise ImageError("inference_failed") from None
