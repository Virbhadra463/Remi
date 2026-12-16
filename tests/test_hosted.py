import sqlite3
from contextlib import closing
from pathlib import Path

import pytest
from cryptography.exceptions import InvalidTag

from api import hosted
from api.index_store import IndexStateError, writer


def test_snapshot_round_trip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(hosted, "CHUNK", 1024)
    key = tmp_path / "private.key"
    with (
        writer(tmp_path / "local.sqlite") as db,
        closing(sqlite3.connect(":memory:")) as remote,
    ):

        def query(sql: str, *args: str) -> list[str]:
            with remote:
                return [str(r[0]) for r in remote.execute(sql, args)]

        db.execute("INSERT INTO photos VALUES('private_photo','revision','model')")
        db.commit()
        hosted.publish(query, db, key)
        active = query("SELECT generation FROM remi_active")[0]
        assert len(query("SELECT body FROM remi_snapshots")) > 1
        assert "private_photo" not in "".join(remote.iterdump())
        assert hosted.restore(query, key.read_bytes(), active) == db.serialize()
        with pytest.raises(IndexStateError, match="original_key_required"):
            hosted.publish(query, db, tmp_path / "other.key")
        with pytest.raises(InvalidTag):
            hosted.restore(query, b"x" * 32, active)

        def broken(sql: str, *args: str) -> list[str]:
            if sql.startswith("INSERT INTO remi_snapshots"):
                raise OSError
            return query(sql, *args)

        with pytest.raises(OSError):
            hosted.publish(broken, db, key)
        assert query("SELECT generation FROM remi_active") == [active]
        hosted.publish(query, db, key)
        assert query("SELECT DISTINCT generation FROM remi_snapshots") == query(
            "SELECT generation FROM remi_active"
        )


def test_invalid_host(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TURSO_DATABASE_URL", "libsql://example.turso.io.other.example")
    monkeypatch.setenv("TURSO_AUTH_TOKEN", "fake")
    with pytest.raises(IndexStateError):
        hosted.Turso()
