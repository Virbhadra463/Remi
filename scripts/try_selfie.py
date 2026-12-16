"""Single-use local selfie preview. No network or persistent reference."""

import secrets
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox

from fastapi import HTTPException

from api.search_routes import MAX_SELFIE, service


def main() -> None:
    window = tk.Tk()
    window.withdraw()
    user = secrets.token_bytes(32)
    try:
        if not messagebox.askyesno(
            "Remi · Selfie check",
            "Use my selfie for a one-time face search on this PC? Remi discards the reference after matching. No photo or reference is uploaded.",
        ):
            return
        name = filedialog.askopenfilename(
            title="Choose one clear selfie",
            filetypes=[("Selfie", "*.jpg *.jpeg *.png *.webp *.heic *.heif")],
        )
        if not name:
            return
        with Path(name).open("rb") as source:
            data = source.read(MAX_SELFIE + 1)
        if len(data) > MAX_SELFIE:
            messagebox.showerror("Remi", "Choose a selfie smaller than 12 MiB.")
            return
        hits = [m for m in service.results(user, data, True) if m.kind == "match"]
        del data
        service.references.pop(user, None)
        messagebox.showinfo(
            "Remi · Selfie check",
            f"Candidate photos: {len(hits)}\n\nThese are suggestions. The gallery is still in development. Your selfie reference has been discarded.",
        )
    except HTTPException as exc:
        messagebox.showerror(
            "Remi",
            {
                "no_face": "No face detected. Try a brighter, front-facing selfie.",
                "multiple_faces": "Choose a selfie showing only you.",
                "unreadable_selfie": "Could not decode the selfie. Try a JPEG.",
            }.get(str(exc.detail), "Check the local index and model files."),
        )
    except OSError:
        messagebox.showerror("Remi", "The selected file could not be read.")
    finally:
        service.references.pop(user, None)
        window.destroy()


if __name__ == "__main__":
    main()
