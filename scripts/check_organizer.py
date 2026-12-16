"""Exercise the actual desktop controls using a private temporary database."""

import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from api import organizer
from api.index_store import writer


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
            panel.start.invoke()
            thread.assert_not_called()
            panel.check.invoke()
            panel.start.invoke()
            panel.start.invoke()
            thread.return_value.start.assert_called_once()
            panel.stop.invoke()
            assert panel.pause.is_set()
            with writer(organizer.DB) as db, db:
                db.execute(
                    "INSERT INTO batch VALUES('sample','v','model','invalid_image')"
                )
            panel.events.put("idle")
            panel.poll()
            panel.retry.invoke()
            thread.return_value.start.assert_called_once()
            panel.check.invoke()
            panel.retry.invoke()
            assert thread.call_args.kwargs["args"] == (False, 50, True)
            assert thread.return_value.start.call_count == 2
            drive.assert_not_called()
            print(
                "PASS organizer idle, consent, single start, pause and targeted retry"
            )
    finally:
        window.destroy()


if __name__ == "__main__":
    main()
