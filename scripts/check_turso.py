"""Round-trip a synthetic encrypted snapshot with isolated temporary names."""

import secrets
from pathlib import Path
from tempfile import TemporaryDirectory

from api.hosted import Turso, publish, restore
from api.index_store import writer


def main() -> None:
    prefix = "test_" + secrets.token_hex(8) + "_"
    client = Turso()

    def query(sql: str, *args: str) -> list[str]:
        return client(sql.replace("remi_", prefix), *args)

    try:
        with TemporaryDirectory() as tmp, writer(Path(tmp) / "test.sqlite") as db:
            key = Path(tmp) / "test.key"
            with db:
                db.execute("INSERT INTO photos VALUES ('synthetic','sample','test')")
            publish(query, db, key)
            generation = query("SELECT generation FROM remi_active")[0]
            assert restore(query, key.read_bytes(), generation) == db.serialize()
    finally:
        query("DROP TABLE IF EXISTS remi_snapshots")
        query("DROP TABLE IF EXISTS remi_active")
    print("PASS encrypted synthetic round trip and test-table cleanup")


if __name__ == "__main__":
    main()
