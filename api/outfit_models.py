"""Optional organizer-only models. Never download on startup."""

from hashlib import sha256
from pathlib import Path

import requests

from api.models import BASE

FILES = {
    "yolox_nano.onnx": (
        "https://github.com/Megvii-BaseDetection/YOLOX/releases/download/0.1.1rc0/yolox_nano.onnx",
        "c789161ed43c8269fcd4e67c67eeeb4e80c622da2eb296a20bc6007bd18a0b7d",
    ),
    "osnet.onnx": (
        "https://huggingface.co/anriha/osnet_x0_25_msmt17/resolve/1e22b925c70caa5591e9fab3f5540af8484bcad8/osnet_x0_25_msmt17.onnx",
        "e78604f4ccda49b8f41cd0f8f7303800ce75d2361895ebb0729513c1bf53d277",
    ),
}


def verified(name: str, *, install: bool = False) -> Path:
    url, digest = FILES[name]
    path = BASE / name
    if install and not path.is_file():
        response = requests.get(url, timeout=(10, 120))
        response.raise_for_status()
        if sha256(response.content).hexdigest() != digest:
            raise ValueError("invalid_outfit_model")
        BASE.mkdir(parents=True, exist_ok=True)
        path.write_bytes(response.content)
    if not path.is_file() or sha256(path.read_bytes()).hexdigest() != digest:
        raise ValueError("missing_or_invalid_outfit_model")
    return path


if __name__ == "__main__":
    for name in FILES:
        verified(name, install=True)
    print("Verified YOLOX Nano and OSNet")
