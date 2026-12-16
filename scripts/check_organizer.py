"""Exercise the actual desktop controls using a private temporary database."""

import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import MagicMock, patch

from api import organizer
from api.drive import Inventory, Item
from api.index_store import writer
from api.indexing import Progress
from api.thumbnail_store import Store, identity


def main() -> None:
    window = tk.Tk()
    window.withdraw()
    try:
        with (
            TemporaryDirectory() as temp,
            patch.object(organizer, "DB", Path(temp) / "test.sqlite"),
            patch.object(organizer, "Thread") as thread,
            patch.object(organizer, "connect") as drive,
        ):
            panel = organizer.Organizer(window)
            window.update_idletasks()
            assert panel.connections.get() == 2
            panel.modes[2].invoke()
            assert panel.connections.get() == 4
            panel.start.invoke()
            thread.assert_not_called()
            panel.check.invoke()
            panel.start.invoke()
            panel.start.invoke()
            thread.return_value.start.assert_called_once()
            assert thread.call_args.kwargs["args"] == (False, 50, False, 4)
            panel.modes[0].invoke()
            assert panel.connections.get() == 4
            panel.events.put(
                Progress(state="processing", scheduled=2448, indexed=117, seconds=611.6)
            )
            panel.poll()
            assert panel.eta.get() == "About 3 h 24 min left"
            panel.stop.invoke()
            assert panel.pause.is_set()
            with writer(organizer.DB) as db, db:
                db.execute(
                    "INSERT INTO batch VALUES('sample','v','model','invalid_image')"
                )
            panel.events.put("idle")
            panel.poll()
            panel.modes[0].invoke()
            panel.retry.invoke()
            thread.return_value.start.assert_called_once()
            panel.check.invoke()
            panel.retry.invoke()
            assert thread.call_args.kwargs["args"] == (False, 50, True, 1)
            assert thread.return_value.start.call_count == 2
            with writer(organizer.DB) as db, db:
                db.execute("UPDATE batch SET outcome=NULL")
            panel.events.put("idle")
            panel.poll()
            assert panel.start.cget("text") == "Resume"
            panel.modes[2].invoke()
            panel.check.invoke()
            panel.start.invoke()
            assert thread.call_args.kwargs["args"] == (True, 50, False, 4)
            assert thread.return_value.start.call_count == 3
            panel.events.put("idle")
            panel.poll()
            panel.modes[3].invoke()
            panel.start.invoke()
            assert thread.return_value.start.call_count == 3
            panel.check.invoke()
            panel.start.invoke()
            assert thread.call_args.kwargs["args"] == (True, 50, False, 20)
            panel.events.put(
                Progress(
                    state="processing", scheduled=100, indexed=40, seconds=80, target=16
                )
            )
            panel.poll()
            assert "Adaptive limit: 16 downloads" in panel.eta.get()
            panel.modes[1].invoke()
            assert panel.connections.get() == 20
            drive.assert_not_called()
            # Resume a synthetic batch beyond the default 50-photo start limit.
            clients = [MagicMock() for _ in range(20)]
            clients[0].root = "root"
            drive.side_effect = clients
            items = tuple(
                Item(id=str(i), mimeType="image/jpeg", md5Checksum="v")
                for i in range(120)
            )
            clients[0].scan.return_value = Inventory(1, 1, items)
            clients[0].read_photo.return_value = b"synthetic"
            with writer(organizer.DB) as db, db:
                db.executemany(
                    "INSERT INTO batch VALUES(?, 'v', 'model', NULL)",
                    ((item.id,) for item in items),
                )
            with (
                patch.object(organizer, "OpenCVFaces") as engine,
                patch("api.adaptive.memory_limit", return_value=20),
            ):
                engine.return_value.version = "model"
                engine.return_value.extract.return_value = []
                engine.return_value.thumbnail = b"test"
                panel.work(*thread.call_args.kwargs["args"])
                assert engine.return_value.extract.call_count == 120
            assert clients[0].read_photo.call_count == 120
            assert Store(organizer.DB).existing() == {
                identity("root", item.id, "v") for item in items
            }
            assert all(c.retry_signal is clients[0].retry_signal for c in clients)
            assert clients[0].retry_signal is not None
            for client in clients:
                client.session.__exit__.assert_called_once()
            panel.poll()
            assert panel.status.get() == "120 photos indexed locally"
            print(
                "PASS organizer consent, modes, ETA, pause, retry, Turbo and Adaptive resume"
            )
    finally:
        window.destroy()


if __name__ == "__main__":
    main()
