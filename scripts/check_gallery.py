"""Launch a local build for the isolated browser checks. Never pass the real key."""

import os
import subprocess

from scripts.gallery import gallery

with gallery() as url:
    env = os.environ.copy()
    env.pop("REMI_ORGANIZER_KEY")
    env.pop("REMI_SEARCH_KEYS")
    env["REMI_TEST_URL"] = url.split("#")[0]
    subprocess.run(
        ["node", "scripts/gallery-browser.mjs"], env=env, check=True, timeout=75
    )
