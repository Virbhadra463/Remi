"""Exercise the actual desktop controls using a private temporary database."""

import tkinter as tk
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from api import organizer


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
            drive.assert_not_called()
            print("PASS organizer idle, consent, single start and pause")
    finally:
        window.destroy()


if __name__ == "__main__":
    main()
