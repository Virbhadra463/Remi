"""Local organizer controls. Windows account access is the trust boundary."""

import os
import sqlite3
import tkinter as tk
from contextlib import ExitStack
from functools import partial
from math import ceil
from queue import Empty, Queue
from threading import Event, Thread
from tkinter import ttk

import cv2
import psutil
from google.auth.exceptions import GoogleAuthError

from api.adaptive import MAX_READERS
from api.check_drive import ROOT, connect
from api.clothing import Outfits
from api.drive import DriveError
from api.index_store import IndexStateError, outfit_batch, pending, retryable, writer
from api.indexing import Progress, run
from api.thumbnail_store import Store, identity
from api.vision import OpenCVFaces

DB = ROOT / "data" / "remi.sqlite3"
PAPER = "#F6F2E8"
BLUE = "#4056A1"
INK = "#242746"


def remaining(event: Progress) -> str:
    done = event.indexed + event.failed
    if event.state != "processing" or done >= event.scheduled:
        return ""
    if done < 5:
        return "Estimating time remaining…"
    minutes = ceil(event.seconds * (event.scheduled - done) / done / 60)
    hours, minutes = divmod(minutes, 60)
    return (
        f"About {hours} h {minutes} min left" if hours else f"About {minutes} min left"
    )


class Organizer:
    def __init__(self, window: tk.Tk):
        self.window = window
        window.title("Remi  /  Organizer")
        window.configure(bg=PAPER, padx=32, pady=26)
        window.resizable(False, False)
        self.busy = False
        self.pause = Event()
        self.events: Queue[Progress | str] = Queue()
        self.consent = tk.BooleanVar(window)
        self.status = tk.StringVar(window)
        self.stats = tk.StringVar(window)
        self.resources = tk.StringVar(window)
        self.eta = tk.StringVar(window)
        self.connections = tk.IntVar(window, value=2)
        self.process = psutil.Process()
        self.peak = 0
        tk.Label(
            window,
            text="REMI     /     PRIVATE COLLECTION",
            bg=PAPER,
            fg=BLUE,
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w")
        tk.Label(
            window,
            text="Index trip photos",
            bg=PAPER,
            fg=INK,
            font=("Georgia", 26, "bold"),
        ).pack(anchor="w", pady=(10, 16))
        tk.Label(
            window,
            textvariable=self.status,
            bg=PAPER,
            fg=INK,
            font=("Segoe UI", 12, "bold"),
        ).pack(anchor="w")
        self.bar = ttk.Progressbar(window, length=510)
        self.bar.pack(fill="x", pady=10)
        for text in (self.stats, self.resources, self.eta):
            tk.Label(
                window, textvariable=text, bg=PAPER, fg=INK, font=("Segoe UI", 10)
            ).pack(anchor="w")
        speeds = tk.Frame(window, bg=PAPER)
        speeds.pack(anchor="w", pady=(10, 0))
        tk.Label(
            speeds,
            text="Drive downloads",
            bg=PAPER,
            fg=BLUE,
            font=("Segoe UI", 10, "bold"),
        ).pack(side="left", padx=(0, 8))
        self.modes: list[tk.Radiobutton] = []
        for label, count in (
            ("Eco (1)", 1),
            ("Balanced (2)", 2),
            ("Turbo (4)", 4),
            ("Adaptive (4–20)", MAX_READERS),
        ):
            mode = tk.Radiobutton(
                speeds,
                text=label,
                variable=self.connections,
                value=count,
                bg=PAPER,
                fg=INK,
                activebackground=PAPER,
                font=("Segoe UI", 10),
            )
            mode.pack(side="left", padx=4)
            self.modes.append(mode)
        self.check = tk.Checkbutton(
            window,
            text="Everyone pictured has agreed to face indexing on this PC.",
            variable=self.consent,
            command=self.controls,
            bg=PAPER,
            fg=INK,
            font=("Segoe UI", 11),
        )
        self.check.pack(anchor="w", pady=(20, 12))
        self.expand = tk.BooleanVar(window)
        self.full = tk.Checkbutton(
            window,
            text="I reviewed the test batch. Include all remaining photos this time.",
            variable=self.expand,
            bg=PAPER,
            fg=INK,
            font=("Segoe UI", 10),
            state="disabled",
        )
        self.full.pack(anchor="w", pady=(0, 10))
        self.revisit = tk.BooleanVar(window)
        self.recheck = tk.Checkbutton(
            window,
            text="Also check older photos for rotated faces (once).",
            variable=self.revisit,
            bg=PAPER,
            fg=INK,
            font=("Segoe UI", 10),
        )
        self.recheck.pack(anchor="w", pady=(0, 10))
        self.outfits = tk.BooleanVar(window)
        self.outfit_check = tk.Checkbutton(
            window,
            text="Enable outfit matching. Everyone pictured agrees to this scan.",
            variable=self.outfits,
            command=self.controls,
            bg=PAPER,
            fg=INK,
            font=("Segoe UI", 10),
        )
        self.outfit_check.pack(anchor="w", pady=(0, 8))
        self.saved_outfits = False
        buttons = tk.Frame(window, bg=PAPER)
        buttons.pack(fill="x")
        self.start = tk.Button(
            buttons,
            text="Index new photos",
            command=self.begin,
            bg=BLUE,
            fg="white",
            disabledforeground="#C5CBE3",
            relief="flat",
            font=("Segoe UI", 11, "bold"),
            padx=18,
            pady=8,
        )
        self.start.pack(side="left")
        self.stop = tk.Button(
            buttons,
            text="Pause",
            command=self.request_pause,
            relief="flat",
            font=("Segoe UI", 11),
            padx=14,
            pady=8,
        )
        self.stop.pack(side="left", padx=12)
        self.retry = tk.Button(
            buttons,
            text="Retry + finish batch",
            command=lambda: self.begin(retry=True),
            font=("Segoe UI", 11),
            relief="flat",
            padx=10,
            pady=8,
        )
        self.retry.pack(side="left")
        self.failed = 0
        self.resume = False
        self.refresh()
        self.controls()
        window.protocol("WM_DELETE_WINDOW", self.close)
        window.after(250, self.poll)

    def refresh(self) -> None:
        try:
            with writer(DB) as db:
                self.resume = pending(db) > 0
                self.failed = retryable(db)
                count = db.execute("SELECT count(*) FROM photos").fetchone()[0]
                scanned = db.execute("SELECT count(*) FROM outfit_scans").fetchone()[0]
                self.saved_outfits = outfit_batch(db)
                self.outfits.set(False)
                self.outfit_check.configure(
                    state="disabled"
                    if self.resume and not self.saved_outfits
                    else "normal"
                )
                self.status.set(
                    f"{count:,} photos indexed locally ? {scanned:,} checked for outfits"
                )
                if self.saved_outfits and (self.resume or self.failed):
                    self.status.set(
                        "Confirm outfit consent again to resume or retry this scan."
                    )
                self.expand.set(False)
                self.revisit.set(False)
                self.recheck.configure(
                    state="normal"
                    if count and not self.resume and not self.failed
                    else "disabled"
                )
                self.full.configure(
                    state="normal"
                    if count and not self.resume and not self.failed
                    else "disabled"
                )
        except (IndexStateError, sqlite3.Error, OSError):
            self.status.set(
                "Index unavailable. Close other organizer windows and reopen."
            )
            self.check.configure(state="disabled")
        self.start.configure(text="Resume" if self.resume else "Index new photos")
        if not self.resources.get():
            self.resources.set("Default batch   /   50 photos   /   2 OpenCV threads")

    def controls(self) -> None:
        for mode in self.modes:
            mode.configure(state="disabled" if self.busy else "normal")
        enabled = self.consent.get() and not self.busy
        same = self.saved_outfits == self.outfits.get()
        self.start.configure(
            state="normal" if enabled and (not self.resume or same) else "disabled"
        )
        self.retry.configure(
            state="normal" if enabled and self.failed and same else "disabled"
        )
        self.stop.configure(
            state="normal" if self.busy and not self.pause.is_set() else "disabled"
        )

    def begin(self, retry: bool = False) -> None:
        if self.busy or not self.consent.get():
            return
        self.pause.clear()
        self.busy = True
        self.peak = 0
        self.bar["value"] = 0
        self.status.set("Loading verified models…")
        self.stats.set("")
        self.resources.set("")
        self.eta.set("")
        self.check.configure(state="disabled")
        self.controls()
        self.full.configure(state="disabled")
        self.recheck.configure(state="disabled")
        self.outfit_check.configure(state="disabled")
        Thread(
            target=self.work,
            args=(
                self.resume,
                None if self.expand.get() else 50,
                retry,
                self.connections.get(),
                self.revisit.get(),
                self.outfits.get(),
            ),
            daemon=False,
        ).start()

    def work(
        self,
        resume: bool,
        limit: int | None,
        retry: bool,
        connections: int,
        revisit: bool,
        outfits: bool,
    ) -> None:
        try:
            engine = OpenCVFaces(thumbnails=True, rotations=True)
            clothes = Outfits() if outfits else None
            store = Store(DB)
            with ExitStack() as sessions:
                drive = connect()

                def cache_photo(file_id: str, checksum: str) -> None:
                    if engine.thumbnail is None:
                        return
                    try:
                        if not store.path.exists():
                            store.initialize()
                        store.put(
                            identity(drive.root, file_id, checksum), engine.thumbnail
                        )
                    except (sqlite3.Error, OSError):
                        # Thumbnails are rebuildable. Keep the committed index intact.
                        pass

                sessions.enter_context(drive.session)
                adaptive = connections == MAX_READERS
                signal = Event() if adaptive else None
                drive.retry_signal = signal
                extra = []
                for _ in range(connections - 1):
                    reader = connect()
                    reader.retry_signal = signal
                    sessions.enter_context(reader.session)
                    extra.append(partial(drive.read_photo, transport=reader))
                run(
                    DB,
                    drive,
                    engine,
                    consent=True,
                    outfit_consent=outfits,
                    clothing=clothes.read if clothes else None,
                    resume=resume,
                    retry=retry,
                    revisit=revisit,
                    limit=limit,
                    pause=self.pause,
                    report=self.events.put,
                    extra_readers=extra,
                    adaptive=adaptive,
                    retry_signal=signal,
                    on_saved=cache_photo,
                )
        except (DriveError, IndexStateError) as exc:
            self.events.put(str(exc))
        except (
            GoogleAuthError,
            sqlite3.Error,
            OSError,
            ValueError,
            cv2.error,
            RuntimeError,
        ):
            self.events.put("Check credentials, models and local storage.")
        finally:
            self.events.put("idle")

    def request_pause(self) -> None:
        self.pause.set()
        self.controls()
        self.status.set("Pausing after the current step…")

    def close(self) -> None:
        if self.busy:
            self.request_pause()
        else:
            self.window.destroy()

    def poll(self) -> None:
        if self.busy:
            self.peak = max(self.peak, self.process.memory_info().rss)
        while True:
            try:
                event = self.events.get_nowait()
            except Empty:
                break
            if event == "idle":
                self.busy = False
                self.consent.set(False)
                self.check.configure(state="normal")
                self.refresh()
                self.controls()
            elif isinstance(event, str):
                self.eta.set("")
                self.stats.set("Stopped  /  " + event)
            else:
                eta = remaining(event)
                if event.target and eta:
                    eta += f"    /    Adaptive limit: {event.target} downloads"
                self.eta.set(eta)
                done = event.indexed + event.failed
                self.bar["value"] = 100 * done / max(1, event.scheduled)
                self.status.set(
                    "Scanning Drive…"
                    if event.state == "scanning"
                    else f"{done} of {event.scheduled}   /   {event.skipped} unchanged"
                )
                self.stats.set(
                    f"{event.state.title()}   ·   {event.indexed} indexed   ·   {event.faces} faces ? {event.outfits} outfits   ·   {event.failed} failed   {event.last_error}"
                )
                cpu = (
                    100
                    * event.cpu_seconds
                    / max(event.seconds, 0.001)
                    / (os.cpu_count() or 1)
                )
                rate = 60 * done / max(event.seconds, 0.001)
                self.resources.set(
                    f"{event.seconds:.1f} s   /   {cpu:.1f}% avg CPU   /   {self.peak // 1048576} MiB peak   /   {rate:.1f} photos/min"
                )
        self.window.after(250, self.poll)


if __name__ == "__main__":
    root = tk.Tk()
    Organizer(root)
    root.mainloop()
