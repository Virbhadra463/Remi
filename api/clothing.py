"""Organizer-only full-body detection and clothing descriptors."""

import cv2
import numpy as np
from numpy.typing import NDArray

from api.decoding import decode
from api.index_store import Clothing
from api.indexing import ImageError
from api.outfit_models import verified
from api.vision import Box, original_box, overlaps

Frame = NDArray[np.uint8]
SIDE = 416


def colour(part: Frame) -> NDArray[np.float32]:
    # Joint Lab bins retain the distinction between black, grey and white.
    lab = cv2.cvtColor(part, cv2.COLOR_BGR2LAB)
    hist = cv2.calcHist(
        [lab], [0, 1, 2], None, [8, 4, 4], [0, 256, 0, 256, 0, 256]
    ).reshape(-1)
    return np.asarray(np.sqrt(hist / max(1, float(hist.sum()))), dtype=np.float32)


class Outfits:
    def __init__(self) -> None:
        self.people = cv2.dnn.readNetFromONNX(str(verified("yolox_nano.onnx")))
        self.encoder = cv2.dnn.readNetFromONNX(str(verified("osnet.onnx")))
        grids = []
        for step in (8, 16, 32):
            n = SIDE // step
            y, x = np.indices((n, n))
            grids.append(
                np.stack((x, y, np.full_like(x, step)), axis=-1).reshape(-1, 3)
            )
        self.grid = np.concatenate(grids).astype(np.float32)

    def read(self, data: bytes) -> list[Clothing]:
        try:
            return self.extract(decode(data))
        except (ValueError, cv2.error):
            raise ImageError("outfit_inference_failed") from None

    def detect(self, frame: Frame) -> list[tuple[float, Box]]:
        h, w = frame.shape[:2]
        ratio = SIDE / max(h, w)
        rw, rh = max(1, round(w * ratio)), max(1, round(h * ratio))
        canvas = np.full((SIDE, SIDE, 3), 114, np.uint8)
        canvas[:rh, :rw] = cv2.resize(frame, (rw, rh))
        self.people.setInput(cv2.dnn.blobFromImage(canvas))
        pred = np.asarray(self.people.forward()).reshape(-1, 85)
        scores = pred[:, 4] * pred[:, 5]
        found: list[tuple[float, Box]] = []
        for i in np.flatnonzero(scores >= 0.45):
            gx, gy, s = self.grid[i]
            x, y = (pred[i, :2] + [gx, gy]) * s
            a, b = np.exp(pred[i, 2:4]) * s / 2
            box: Box = (
                max(0.0, float((x - a) / rw)),
                max(0.0, float((y - b) / rh)),
                min(1.0, float((x + a) / rw)),
                min(1.0, float((y + b) / rh)),
            )
            if (box[3] - box[1]) * h >= 72 and (box[2] - box[0]) * w >= 28:
                found.append((float(scores[i]), box))
        return found

    def describe(self, crop: Frame) -> bytes:
        small = np.asarray(cv2.resize(crop, (128, 256)), dtype=np.uint8)
        # Exclude the head from appearance features and sample central clothing.
        small[:48] = (104, 116, 124)
        rgb = small[:, :, ::-1].astype(np.float32) / 255
        rgb = (rgb - [0.485, 0.456, 0.406]) / [0.229, 0.224, 0.225]
        self.encoder.setInput(
            np.ascontiguousarray(rgb.transpose(2, 0, 1)[None], dtype=np.float32)
        )
        vec = np.asarray(self.encoder.forward()).reshape(-1)
        norm = float(np.linalg.norm(vec))
        if vec.size != 512 or not np.isfinite(norm) or norm <= 0:
            raise ValueError("invalid_outfit")
        return (
            np.concatenate(
                (
                    vec / norm,
                    colour(small[55:127, 32:96]),
                    colour(small[145:215, 32:96]),
                )
            )
            .astype("<f2")
            .tobytes()
        )

    def extract(self, image: Frame) -> list[Clothing]:
        candidates = []
        for turns in range(4):
            frame = np.ascontiguousarray(np.rot90(image, turns))
            for score, box in self.detect(frame):
                candidates.append((score, turns, box))
        result: list[Clothing] = []
        for _, turns, box in sorted(candidates, reverse=True):
            original = original_box(box, turns)
            if any(overlaps(original, item.box) for item in result):
                continue
            frame = np.rot90(image, turns)
            h, w = frame.shape[:2]
            l, t, r, b = box
            crop = frame[int(t * h) : int(b * h), int(l * w) : int(r * w)]
            result.append(Clothing(original, turns, self.describe(crop)))
        return result
