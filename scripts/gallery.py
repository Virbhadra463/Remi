"""Start the private organizer web app on two ephemeral loopback ports."""

import os
import secrets
import sys
import time
import webbrowser
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

from scripts.verify import HOST, free_port, server

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def gallery() -> Iterator[str]:
    web, api = free_port(), free_port()
    while web == api:
        web = free_port()
    token = secrets.token_urlsafe(32)
    os.environ["API_ORIGIN"] = f"http://{HOST}:{api}"
    os.environ["REMI_SEARCH_KEYS"] = token
    os.environ["REMI_ORGANIZER_KEY"] = token
    os.environ["NEXT_TELEMETRY_DISABLED"] = "1"
    url = f"http://{HOST}:{web}/"
    backend = [
        sys.executable,
        "-m",
        "uvicorn",
        "api.main:app",
        "--no-access-log",
        "--host",
        HOST,
        "--port",
        api,
    ]
    frontend = [
        "node",
        "node_modules/next/dist/bin/next",
        "start",
        "-H",
        HOST,
        "-p",
        web,
    ]
    with server(backend, os.environ["API_ORIGIN"] + "/health"), server(frontend, url):
        yield url + "#" + token


if __name__ == "__main__":
    os.chdir(ROOT)
    with gallery() as link:
        print("Keep this window open for Remi. Press Ctrl+C to close the gallery.")
        webbrowser.open(link)
        try:
            while True:
                time.sleep(1)
        except KeyboardInterrupt:
            pass
