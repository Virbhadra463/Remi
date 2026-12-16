"""CPU-only extraction from in-memory Drive content."""

from io import BytesIO

import cv2
import numpy as np
from numpy.typing import NDArray
from PIL import Image, ImageOps

from api.index_store import Face
from api.indexing import ImageError
from api.models import REV, paths


class OpenCVFaces:
    version = "yunet-sface-v1-" + REV

    def __init__(self) -> None:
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
            raise ImageError
        return (vector / norm).astype("<f4").tobytes()

    def extract(self, data: bytes) -> list[Face]:
        try:
            with Image.open(BytesIO(data)) as source:
                if source.width * source.height > 60000000 or min(source.size) < 32:
                    raise ImageError
                source.thumbnail((1280, 1280))
                rgb = ImageOps.exif_transpose(source).convert("RGB")
                image = np.ascontiguousarray(
                    np.asarray(rgb)[:, :, ::-1], dtype=np.uint8
                )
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
            return result
        except (
            OSError,
            ValueError,
            SyntaxError,
            Image.DecompressionBombError,
            cv2.error,
        ):
            raise ImageError from None
