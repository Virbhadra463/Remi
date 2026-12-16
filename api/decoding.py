"""Decode camera originals without writing a converted copy."""

import os
from io import BytesIO

import numpy as np
import pillow_heif
from numpy.typing import NDArray
from PIL import Image, ImageOps, UnidentifiedImageError

from api.indexing import ImageError

os.environ.setdefault("OMP_NUM_THREADS", "2")
pillow_heif.register_heif_opener(decode_threads=2)
MAX_PIXELS = 60_000_000


def _check(width: int, height: int) -> None:
    if width * height > MAX_PIXELS or min(width, height) < 32:
        raise ImageError("unsupported_dimensions")


def _raw(data: bytes) -> Image.Image:
    import rawpy

    try:
        with rawpy.imread(BytesIO(data)) as raw:
            _check(raw.sizes.width, raw.sizes.height)
            # LibRaw applies camera orientation while rendering.
            return Image.fromarray(
                raw.postprocess(half_size=True, use_camera_wb=True, output_bps=8)
            )
    except (rawpy.LibRawError, OSError, ValueError, RuntimeError):
        raise ImageError("raw_decode_failed") from None


def decode(data: bytes) -> NDArray[np.uint8]:
    tiff = data.startswith((b"II*\x00", b"MM\x00*"))
    try:
        try:
            source: Image.Image = Image.open(BytesIO(data))
        except UnidentifiedImageError:
            if not tiff:
                raise
            source = _raw(data)
        if source.format == "TIFF" and 50706 in source.getexif():
            source.close()
            source = _raw(data)
        with source:
            _check(*source.size)
            source.thumbnail((1280, 1280))
            rgb = ImageOps.exif_transpose(source).convert("RGB")
            return np.ascontiguousarray(np.asarray(rgb)[:, :, ::-1], dtype=np.uint8)
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise ImageError("decode_failed") from None
