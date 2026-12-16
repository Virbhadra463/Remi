import json
import os
import shutil
import socket
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from urllib.request import ProxyHandler, build_opener

HOST = "127.0.0.1"
http = build_opener(ProxyHandler({}))


def free_port() -> str:
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        return str(sock.getsockname()[1])


@contextmanager
def server(args: list[str], url: str) -> Iterator[str]:
    with subprocess.Popen(args) as process:
        try:
            deadline = time.monotonic() + 45
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(f"Server exited before serving {url}")
                try:
                    with http.open(url, timeout=5) as response:
                        body = response.read().decode()
                    break
                except OSError:
                    time.sleep(0.3)
            else:
                raise TimeoutError(url)
            yield body
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    process.kill()


def smoke() -> None:
    api = free_port()
    web = free_port()
    while web == api:
        web = free_port()
    os.environ["API_ORIGIN"] = f"http://{HOST}:{api}"
    url = f"http://{HOST}:{web}/"
    frontend = [
        "node",
        "node_modules/next/dist/bin/next",
        "start",
        "-H",
        HOST,
        "-p",
        web,
    ]
    backend = [
        sys.executable,
        "-m",
        "uvicorn",
        "api.main:app",
        "--host",
        HOST,
        "--port",
        api,
    ]
    with server(frontend, url) as page:
        assert "Trip Photo Finder" in page and "API unavailable" in page
        print("PASS offline", flush=True)
        with server(backend, os.environ["API_ORIGIN"] + "/health") as health:
            assert json.loads(health) == {"status": "ok"}
            with http.open(url, timeout=8) as response:
                html = response.read().decode()
            assert "API connected" in html and "API unavailable" not in html
            print("PASS connected", flush=True)


if __name__ == "__main__":
    os.environ["NEXT_TELEMETRY_DISABLED"] = "1"
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise RuntimeError("Install npm")
    for command in [
        ["ruff", "check", "api", "scripts", "tests"],
        ["mypy", "api", "scripts", "tests"],
        ["pytest", "-q"],
        [npm, "run", "lint"],
        [npm, "run", "typecheck"],
        [npm, "run", "build"],
    ]:
        subprocess.run(command, check=True)
    smoke()
