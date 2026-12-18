"use client";
import { useEffect, useRef, useState } from "react";
import Image from "next/image";
import { Camera, ImagePlus, X, Video } from "lucide-react";
import { api, type Match } from "../service";
import { Button } from "./Button";

export function Selfie({
  hosted,
  trusted,
  camera,
  close,
  onMatches,
}: {
  hosted: boolean;
  trusted: boolean;
  camera: boolean;
  close: () => void;
  onMatches: (data: Match[]) => void;
}) {
  const dialog = useRef<HTMLDialogElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const stream = useRef<MediaStream | null>(null);

  const [cam, setCam] = useState(camera);
  const [recording, setRecording] = useState(false);
  const [media, setMedia] = useState<{ file: Blob; url: string }>();
  const file = media?.file;
  function setFile(blob?: Blob) {
    setMedia(blob ? { file: blob, url: URL.createObjectURL(blob) } : undefined);
  }
  const [error, setError] = useState("");
  const [consent, agree] = useState(false);
  const [available, setAvailable] = useState<boolean>();
  const [outfits, setOutfits] = useState(false);
  useEffect(() => {
    const abort = new AbortController();
    api("search/outfits", { signal: abort.signal })
      .then((r) => r.json())
      .then((data) => {
        if (!abort.signal.aborted) setAvailable(data.available === true);
      })
      .catch(() => {});
    return () => abort.abort();
  }, []);
  const [busy, setBusy] = useState(false);
  const chosen = useRef<HTMLInputElement>(null);
  const clip = file?.type.startsWith("video/");
  const [ready, setReady] = useState(false);
  useEffect(() => {
    const modal = dialog.current!;
    modal.showModal();
    return () => {
      modal.close();
      stream.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);
  useEffect(
    () => () => {
      if (media) URL.revokeObjectURL(media.url);
    },
    [media],
  );
  async function record() {
    setError("");
    setRecording(true);
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: "user", width: { ideal: 960 } },
        audio: false,
      });
      if (!video.current) {
        media.getTracks().forEach((t) => t.stop());
        return;
      }
      stream.current = media;
      video.current.srcObject = media;
      await video.current.play();
      const mimeType = "video/webm;codecs=vp8";
      const r = MediaRecorder.isTypeSupported(mimeType)
        ? new MediaRecorder(media, { mimeType })
        : new MediaRecorder(media);
      const chunks: Blob[] = [];
      r.ondataavailable = (e) => {
        if (e.data.size) chunks.push(e.data);
      };
      r.onstop = () => {
        media.getTracks().forEach((t) => t.stop());
        if (!dialog.current) return;
        setRecording(false);
        if (!chunks.length) {
          setError("The clip was empty. Try again.");
          return;
        }
        if (video.current) video.current.srcObject = null;
        setReady(false);
        setFile(
          new Blob(chunks, {
            type: chunks[0].type || r.mimeType || "video/webm",
          }),
        );
        setCam(false);
      };
      r.start();
      setTimeout(() => {
        if (r.state === "recording") r.stop();
      }, 3000);
    } catch {
      stream.current?.getTracks().forEach((t) => t.stop());
      setRecording(false);
      setError(
        "Camera unavailable. Allow camera access or choose a file instead.",
      );
    }
  }
  async function submit() {
    if (!file || !consent) return;
    setBusy(true);
    setError("");
    try {
      let data = file;
      if (clip) {
        const v = video.current!;
        v.pause();
        const canvas = document.createElement("canvas");
        const scale = Math.min(1, 1280 / Math.max(v.videoWidth, v.videoHeight));
        canvas.width = v.videoWidth * scale;
        canvas.height = v.videoHeight * scale;
        canvas
          .getContext("2d")!
          .drawImage(v, 0, 0, canvas.width, canvas.height);
        data = await new Promise<Blob>((resolve, reject) =>
          canvas.toBlob(
            (b) =>
              b ? resolve(b) : reject(Error("Choose a clear video frame.")),
            "image/jpeg",
            0.95,
          ),
        );
      }
      const res = await api("search", {
        method: "POST",
        body: data,
        headers: {
          "X-Face-Consent": "yes",
          ...(outfits && available ? { "X-Outfit-Consent": "yes" } : {}),
          "Content-Type": data.type || "image/heic",
        },
      });
      onMatches(await res.json());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Try again.");
      setBusy(false);
    }
  }
  return (
    <dialog
      className="selfie"
      ref={dialog}
      aria-labelledby="selfie-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <button
        className="close"
        disabled={busy}
        aria-label="Close"
        onClick={close}
      >
        <X />
      </button>
      <h2 id="selfie-title">{cam ? "Record a selfie" : "Find your photos"}</h2>
      <p>
        {cam
          ? "Look into the camera. We’ll record three seconds without sound."
          : clip
            ? "Pause on a clear frame. Only that frame is used for matching."
            : "Use a clear front-facing picture with only you in it."}
      </p>
      <input
        hidden
        ref={chosen}
        type="file"
        accept="image/jpeg,image/png,image/webp,image/heic,image/heif,.heic,.heif,video/*"
        onChange={(e) => {
          const f = e.target.files?.[0];
          if (!f) return;
          e.target.value = "";
          if (f.size > (f.type.startsWith("video/") ? 80 : 12) * 1024 * 1024) {
            setError("Choose a smaller file (12 MB photo or 80 MB clip).");
            return;
          }
          setFile(f);
          setReady(false);
          setError("");
          setCam(false);
        }}
      />
      {cam ? (
        <>
          <video
            className="preview"
            aria-label="Camera"
            ref={video}
            autoPlay
            muted
            playsInline
            hidden={!recording}
          />
          <Button disabled={recording} onClick={record}>
            <Video size={20} />
            {recording ? "Recording…" : "Record 3 seconds"}
          </Button>
        </>
      ) : clip ? (
        <video
          key={media?.url}
          src={media?.url}
          className="preview"
          ref={video}
          playsInline
          muted
          controls
          onLoadedData={() => setReady(true)}
          onError={() =>
            setError("This clip cannot play here. Try another format.")
          }
        />
      ) : media ? (
        <Image
          width={360}
          height={235}
          unoptimized
          src={media.url}
          key={media.url}
          className="preview"
          alt="Selected selfie"
          onLoad={(e) => {
            e.currentTarget.hidden = false;
          }}
          onError={(e) => {
            e.currentTarget.hidden = true;
            setError(
              "Preview unavailable. You can still search with a HEIC photo.",
            );
          }}
        />
      ) : (
        <button className="drop" onClick={() => chosen.current?.click()}>
          <ImagePlus size={32} />
          Choose photo or video
          <small>Photos up to 12 MB · Clips up to 80 MB</small>
        </button>
      )}
      <div className="switches">
        {(cam || file) && (
          <button
            disabled={recording || busy}
            onClick={() => chosen.current?.click()}
          >
            Choose another file
          </button>
        )}
        {!cam && (
          <button
            disabled={busy}
            onClick={() => {
              setFile(undefined);
              setCam(true);
              setError("");
            }}
          >
            <Camera size={18} />
            Record a selfie
          </button>
        )}
      </div>
      {error && <p role="alert">{error}</p>}
      {file && (
        <>
          <label className="consent">
            <input
              type="checkbox"
              checked={consent}
              disabled={busy}
              onChange={(e) => agree(e.target.checked)}
            />
            {trusted
              ? "I agree to face matching and saving my encrypted face reference until I delete it, sign out or the 30-day sign-in expires. Remi discards the selfie."
              : hosted
                ? "I agree to send this selfie or selected frame to Remi for face matching. My reference stays in server memory until deletion, sign-out, session expiry or restart."
                : "I agree to face matching on this PC. Remi keeps my face reference in memory until I delete it or stop the server."}
          </label>
          {available ? (
            <label className="consent">
              <input
                type="checkbox"
                checked={outfits}
                disabled={busy}
                onChange={(e) => setOutfits(e.target.checked)}
              />
              Include possible outfit matches. Compare clothing from my face
              matches to find photos where my face is hidden.
            </label>
          ) : available === false ? (
            <p className="reviewNote">
              Outfit suggestions are waiting for the organizer to scan photos.
            </p>
          ) : null}
          <Button
            disabled={busy || !consent || Boolean(clip && !ready)}
            onClick={submit}
          >
            {busy ? "Searching…" : "Find my photos"}
          </Button>
        </>
      )}
    </dialog>
  );
}
