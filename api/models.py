"""Explicit, checksum-pinned OpenCV Zoo downloads. No import-time network."""

from hashlib import sha256
from pathlib import Path

import requests

BASE = Path(__file__).resolve().parents[1] / "data" / "models"
REV = "48b10fa505aeb51fbd127fc60a5c660040e823b7"
FILES = {
    "face_detection_yunet/face_detection_yunet_2023mar.onnx": "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4",
    "face_recognition_sface/face_recognition_sface_2021dec.onnx": "0ba9fbfa01b5270c96627c4ef784da859931e02f04419c829e83484087c34e79",
}


def paths(download: bool = False) -> list[str]:
    result = []
    for name, digest in FILES.items():
        path = BASE / Path(name).name
        if not path.exists() and download:
            BASE.mkdir(parents=True, exist_ok=True)
            url = f"https://media.githubusercontent.com/media/opencv/opencv_zoo/{REV}/models/{name}"
            response = requests.get(url, timeout=(10, 120))
            response.raise_for_status()
            if sha256(response.content).hexdigest() != digest:
                raise ValueError("model_checksum_failed")
            path.write_bytes(response.content)
        if not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("model_missing_or_invalid")
        result.append(str(path))
    return result


if __name__ == "__main__":
    paths(download=True)
    print("YuNet and SFace verified")
