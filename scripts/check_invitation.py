"""Exercise Next cookies against a synthetic hosted service."""

import os
import subprocess

from scripts.verify import HOST, free_port, server


def main() -> None:
    port = free_port()
    url = f"http://{HOST}:{port}/"
    os.environ.update(
        REMI_API="https://test.onrender.com",
        REMI_TEST_URL=url,
        NEXT_TELEMETRY_DISABLED="1",
    )
    with server(
        [
            "node",
            "--require",
            "./scripts/device-fixture.cjs",
            "node_modules/next/dist/bin/next",
            "start",
            "-H",
            HOST,
            "-p",
            port,
        ],
        url,
    ):
        subprocess.run(
            ["node", "scripts/invitation-browser.mjs"], check=True, timeout=60
        )


if __name__ == "__main__":
    main()
