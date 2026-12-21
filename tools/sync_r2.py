"""Manual organizer script to sync WebP thumbnails and manifest.json to Cloudflare R2."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sqlite3
import subprocess
import sys
import tempfile
from contextlib import closing
from datetime import datetime
from io import BytesIO
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from api.check_drive import connect, drive_config  # noqa: E402
from api.drive import Item  # noqa: E402
from api.thumbnail_store import identity  # noqa: E402

WEBP_WIDTH = 360
WEBP_QUALITY = 75


def to_webp(raw: bytes, width: int = WEBP_WIDTH, quality: int = WEBP_QUALITY) -> tuple[bytes, int, int]:
    """Resize an image to at most `width` px wide and encode as WebP."""
    with Image.open(BytesIO(raw)) as img:
        rgb = img.convert("RGB")
        if rgb.width > width:
            height = max(1, round(rgb.height * (width / rgb.width)))
            rgb = rgb.resize((width, height), Image.Resampling.LANCZOS)
        out = BytesIO()
        rgb.save(out, "WEBP", quality=quality, method=4)
        return out.getvalue(), rgb.width, rgb.height


def extract_video_frame_ffmpeg(video_path: Path, width: int = WEBP_WIDTH, quality: int = WEBP_QUALITY) -> tuple[bytes, int, int]:
    """Extract one poster frame from a video file using ffmpeg and convert to WebP."""
    for seek in ("1", "0"):
        proc = subprocess.run(
            [
                "ffmpeg",
                "-v",
                "error",
                "-ss",
                seek,
                "-i",
                str(video_path),
                "-frames:v",
                "1",
                "-f",
                "image2pipe",
                "-vcodec",
                "png",
                "pipe:1",
            ],
            capture_output=True,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout:
            return to_webp(proc.stdout, width=width, quality=quality)
    raise RuntimeError("ffmpeg_frame_failed")


def iso_date(item: Item) -> str | None:
    taken = item.imageMediaMetadata.time if item.imageMediaMetadata else None
    if taken:
        try:
            return datetime.strptime(taken, "%Y:%m:%d %H:%M:%S").isoformat()
        except ValueError:
            pass
    return item.createdTime


def list_r2_objects(s3: Any, bucket: str, prefix: str = "t/") -> dict[str, tuple[str, int]]:
    """Return {key: (etag_md5_hex, size)} for existing R2 objects."""
    existing: dict[str, tuple[str, int]] = {}
    paginator = s3.get_paginator("list_objects_v2")
    for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
        for obj in page.get("Contents", []):
            etag = str(obj.get("ETag", "")).strip('"')
            existing[str(obj["Key"])] = (etag, int(obj["Size"]))
    return existing


def r2_client() -> tuple[Any, str]:
    import boto3  # type: ignore[import-untyped]

    endpoint = os.environ["R2_ENDPOINT_URL"].strip()
    access_key = os.environ["R2_ACCESS_KEY_ID"].strip()
    secret_key = os.environ["R2_SECRET_ACCESS_KEY"].strip()
    bucket = os.environ["R2_BUCKET"].strip()
    s3 = boto3.client(
        "s3",
        endpoint_url=endpoint,
        aws_access_key_id=access_key,
        aws_secret_access_key=secret_key,
        region_name="auto",
    )
    return s3, bucket


def sync(dry_run: bool = False, skip_videos: bool = False) -> None:
    load_dotenv(ROOT / "tools" / ".env", override=False)
    index_path = ROOT / "data" / "remi.sqlite3"
    thumbs_path = ROOT / "data" / "thumbnails.sqlite3"
    if not index_path.is_file() or not thumbs_path.is_file():
        raise SystemExit("Missing data/remi.sqlite3 or data/thumbnails.sqlite3")

    root, _ = drive_config()
    drive = connect()
    with drive.session:
        photo_inventory = drive.scan()
        video_inventory = drive.scan(videos=True)

    drive_photos = {item.id: item for item in photo_inventory.photos if not item.trashed}
    drive_videos = {item.id: item for item in video_inventory.videos if not item.trashed}
    active_ids = set(drive_photos) | set(drive_videos)
    print(f"Drive scan: photos={len(drive_photos)}, videos={len(drive_videos)}")

    with closing(sqlite3.connect(index_path.resolve().as_uri() + "?mode=ro", uri=True)) as idx_db:
        indexed_rows = idx_db.execute("SELECT id, checksum FROM photos ORDER BY rowid").fetchall()

    s3, bucket = r2_client()
    existing = list_r2_objects(s3, bucket, "t/")

    manifest: list[dict[str, object]] = []
    uploaded = 0
    skipped = 0

    with closing(sqlite3.connect(thumbs_path.resolve().as_uri() + "?mode=ro", uri=True)) as th_db:
        for file_id, checksum in indexed_rows:
            item = drive_photos.get(file_id)
            if not item:
                continue
            tile_id = identity(root, file_id, checksum)
            row = th_db.execute("SELECT jpeg FROM tiles WHERE id=?", (tile_id,)).fetchone()
            if not row:
                continue
            webp_bytes, w, h = to_webp(bytes(row[0]))
            key = f"t/{file_id}.webp"
            md5 = hashlib.md5(webp_bytes, usedforsecurity=False).hexdigest()
            prev = existing.get(key)
            if prev == (md5, len(webp_bytes)):
                skipped += 1
            else:
                if dry_run:
                    print(f"[dry-run] upload {key} ({len(webp_bytes)} bytes)")
                else:
                    s3.put_object(
                        Bucket=bucket,
                        Key=key,
                        Body=webp_bytes,
                        ContentType="image/webp",
                        CacheControl="private, max-age=31536000, immutable",
                    )
                uploaded += 1
            if uploaded and uploaded % 250 == 0 and not dry_run:
                print(f"Uploaded {uploaded} thumbnails...", flush=True)
            manifest.append(
                {
                    "id": file_id,
                    "type": "photo",
                    "date": iso_date(item),
                    "width": w,
                    "height": h,
                    "thumb": key,
                    "folders": [list(pair) for pair in item.folder_path],
                }
            )

    has_ffmpeg = False
    if not skip_videos and not dry_run:
        import shutil

        has_ffmpeg = shutil.which("ffmpeg") is not None
        if not has_ffmpeg:
            print("Warning: ffmpeg not found on PATH; skipping video frame extraction.")

    for vid_id, vitem in drive_videos.items():
        key = f"t/{vid_id}.webp"
        if key in existing:
            skipped += 1
            if uploaded and uploaded % 250 == 0 and not dry_run:
                print(f"Uploaded {uploaded} thumbnails...", flush=True)
            manifest.append(
                {
                    "id": vid_id,
                    "type": "video",
                    "date": iso_date(vitem),
                    "thumb": key,
                }
            )
            continue
        if skip_videos:
            continue
        if dry_run:
            print(f"[dry-run] extract & upload video {key}")
            uploaded += 1
            if uploaded and uploaded % 250 == 0 and not dry_run:
                print(f"Uploaded {uploaded} thumbnails...", flush=True)
            manifest.append(
                {
                    "id": vid_id,
                    "type": "video",
                    "date": iso_date(vitem),
                    "thumb": key,
                }
            )
            continue
        if not has_ffmpeg:
            continue
        tmp = tempfile.NamedTemporaryFile(suffix=".mp4", delete=False)
        tmp_path = Path(tmp.name)
        try:
            with drive.session:
                for chunk in drive.stream_video(vid_id, vitem.md5Checksum or ""):
                    tmp.write(chunk)
            tmp.close()
            webp_bytes, w, h = extract_video_frame_ffmpeg(tmp_path)
        finally:
            tmp_path.unlink(missing_ok=True)
        if dry_run:
            print(f"[dry-run] upload {key} ({len(webp_bytes)} bytes)")
        else:
            s3.put_object(
                Bucket=bucket,
                Key=key,
                Body=webp_bytes,
                ContentType="image/webp",
                CacheControl="private, max-age=31536000, immutable",
            )
        uploaded += 1
        manifest.append(
            {
                "id": vid_id,
                "type": "video",
                "date": iso_date(vitem),
                "width": w,
                "height": h,
                "thumb": key,
            }
        )

    expected_keys = {f"t/{fid}.webp" for fid in active_ids}
    stale = [k for k in existing if k not in expected_keys]
    if stale:
        if dry_run:
            print(f"[dry-run] delete {len(stale)} stale objects")
        else:
            for i in range(0, len(stale), 1000):
                s3.delete_objects(
                    Bucket=bucket,
                    Delete={"Objects": [{"Key": k} for k in stale[i : i + 1000]]},
                )

    manifest_bytes = json.dumps(manifest, separators=(",", ":")).encode("utf-8")
    if dry_run:
        print(f"[dry-run] upload manifest.json ({len(manifest)} items, {len(manifest_bytes)} bytes)")
    else:
        s3.put_object(
            Bucket=bucket,
            Key="manifest.json",
            Body=manifest_bytes,
            ContentType="application/json; charset=utf-8",
            CacheControl="private, max-age=60",
        )
    print(f"Done: uploaded={uploaded}, skipped={skipped}, deleted={len(stale)}, manifest={len(manifest)}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Sync WebP thumbnails and manifest.json to R2.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned changes without writing to R2.")
    parser.add_argument("--skip-videos", action="store_true", help="Sync only photo thumbnails.")
    args = parser.parse_args()
    sync(dry_run=args.dry_run, skip_videos=args.skip_videos)


if __name__ == "__main__":
    main()
