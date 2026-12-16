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


class OpenCVFaces:
    version = "yunet-sface-v1-" + REV

    def __init__(self, *, thumbnails: bool = False) -> None:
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
            h, w = image.shape[:2]
            self.detector.setInputSize((w, h))
            _, rows = self.detector.detect(image)
            result = []
            if rows is not None:
                for row in rows:
                    x, y, width, height = map(float, row[:4])
                    box = (
                        max(0.0, x / w),
                        max(0.0, y / h),
                        min(1.0, (x + width) / w),
                        min(1.0, (y + height) / h),
                    )
                    if box[0] < box[2] and box[1] < box[3]:
                        result.append(
                            Face(box, float(row[-1]), self.embedding(image, row))
                        )
            if self.thumbnails:
                try:
                    self.thumbnail = encode(Image.fromarray(image[:, :, ::-1]))
                except (OSError, ValueError):
                    # A preview failure must not turn successful recognition into a retry.
                    pass
            return result
        except (ValueError, cv2.error):
            raise ImageError("inference_failed") from None
