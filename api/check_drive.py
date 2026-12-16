"""Operator-only entry point. Never runs on server startup."""

import json
import os
import re
from pathlib import Path

from dotenv import dotenv_values
from google.auth.exceptions import GoogleAuthError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.service_account import Credentials

from api.drive import Drive, DriveError, check_one

ROOT = Path(__file__).resolve().parents[1]
SCOPE = "https://www.googleapis.com/auth/drive.readonly"


def drive_config() -> tuple[str, Path]:
    config = {**dotenv_values(ROOT / ".env.local", interpolate=False), **os.environ}
    folder = config.get("GOOGLE_DRIVE_FOLDER_ID") or ""
    if not re.fullmatch(r"[A-Za-z0-9_-]+", folder):
        raise DriveError("invalid_folder_id")
    key = ROOT / (config.get("GOOGLE_APPLICATION_CREDENTIALS") or "secrets/drive.json")
    if not key.is_file():
        raise DriveError("credentials_missing")
    return folder, key


def connect() -> Drive:
    folder, key = drive_config()
    try:
        info = json.loads(key.read_text(encoding="utf-8-sig"))
        if (
            info["type"] != "service_account"
            or info["token_uri"] != "https://oauth2.googleapis.com/token"
        ):
            raise ValueError
        credentials = Credentials.from_service_account_info(info, scopes=[SCOPE])  # type: ignore[no-untyped-call]
    except (OSError, TypeError, KeyError, ValueError):
        raise DriveError("credentials_invalid") from None
    return Drive(AuthorizedSession(credentials), folder)  # type: ignore[no-untyped-call]


def main() -> int:
    try:
        drive = connect()
        with drive.session:
            counts = check_one(drive)
    except DriveError as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    except (GoogleAuthError, OSError, ValueError):
        # Google exceptions can contain identifiers, credential paths and URLs.
        print(json.dumps({"error": "drive_check_failed"}))
        return 1
    print(json.dumps({"status": "ok", **counts}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
