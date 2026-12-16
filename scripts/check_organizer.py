"""Exercise the actual desktop controls using a private temporary database."""

import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from api import organizer
from api.index_store import writer
from api.indexing import Progress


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
            drive.assert_not_called()
            print(
                "PASS organizer consent, modes, ETA, pause, targeted retry and Turbo resume"
            )
    finally:
        window.destroy()


if __name__ == "__main__":
    main()
