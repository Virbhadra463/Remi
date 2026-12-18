"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import { ArrowLeft, Film, Play, RefreshCw, X } from "lucide-react";
import { api } from "../service";
import { Button } from "./Button";
import { useMediaFilters, type MediaInfo } from "./MediaFilters";
import { Downloads, Original, Pick, fileSize } from "./Downloads";

type Clip = {
  info: MediaInfo;
  key: string;
  name: string;
  duration: number | null;
  size: number | null;
  mime: string;
};

function duration(ms: number) {
  const seconds = Math.floor(ms / 1000);
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function Poster({ id }: { id: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const [url, setUrl] = useState("");
  useEffect(() => {
    const abort = new AbortController();
    let src = "";
    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        observer.disconnect();
        api("videos/" + id, { signal: abort.signal })
          .then((r) => r.blob())
          .then((blob) => {
            if (!abort.signal.aborted) {
              src = URL.createObjectURL(blob);
              setUrl(src);
            }
          })
          .catch(() => {});
      },
      { rootMargin: "180px" },
    );
    observer.observe(ref.current!);
    return () => {
      observer.disconnect();
      abort.abort();
      if (src) URL.revokeObjectURL(src);
    };
  }, [id]);
  return (
    <div ref={ref} className="clipPoster">
      {url ? <Image unoptimized fill src={url} alt="" /> : <Film size={38} />}
    </div>
  );
}

function Player({ clip, close }: { clip: Clip; close: () => void }) {
  const ref = useRef<HTMLDialogElement>(null);
  const [url, setUrl] = useState("");
  const [failed, fail] = useState(false);
  const [loaded, setLoaded] = useState(0);
  useEffect(() => {
    const dialog = ref.current!;
    dialog.showModal();
    const abort = new AbortController();
    let src = "";
    async function load() {
      const response = await api("videos/download", {
        method: "POST",
        signal: abort.signal,
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ keys: [clip.key], archive: false }),
      });
      if (!response.body) throw Error();
      let size = 0;
      const stream = response.body.pipeThrough(
        new TransformStream<Uint8Array, Uint8Array>({
          transform(chunk, controller) {
            size += chunk.length;
            setLoaded(size);
            controller.enqueue(chunk);
          },
        }),
      );
      const blob = await new Response(stream, {
        headers: { "Content-Type": clip.mime },
      }).blob();
      if (!abort.signal.aborted) {
        src = URL.createObjectURL(blob);
        setUrl(src);
      }
    }
    load().catch(() => {
      if (!abort.signal.aborted) fail(true);
    });
    return () => {
      abort.abort();
      dialog.close();
      if (src) URL.revokeObjectURL(src);
    };
  }, [clip]);
  return (
    <dialog
      className="clipDialog"
      ref={ref}
      onCancel={close}
      aria-label={clip.name}
    >
      <button className="close" aria-label="Close video" onClick={close}>
        <X />
      </button>
      <Original id={clip.key} videoName={clip.name} />
      {failed ? (
        <p role="alert">
          Preview unavailable. Download the original to play it in a compatible
          video player.
        </p>
      ) : url ? (
        <video
          controls
          playsInline
          autoPlay
          muted
          src={url}
          onError={() => fail(true)}
        />
      ) : (
        <p role="status">
          Loading original · {fileSize(loaded)}
          {clip.size ? " of " + fileSize(clip.size) : ""}
        </p>
      )}
      <strong>{clip.name}</strong>
    </dialog>
  );
}

export function Videos({ back }: { back: () => void }) {
  const [all, setClips] = useState<Clip[]>([]);
  const filters = useMediaFilters(
    Object.fromEntries(
      all.map((c) => [c.key, c.info ?? { folders: [], date: null }]),
    ),
  );
  const clips = filters.apply(all, (c) => c.key);
  const [current, open] = useState<Clip>();
  const [revision, refresh] = useState(0);
  const [loading, wait] = useState(true);
  const [failed, fail] = useState(false);
  const [limit, show] = useState(24);
  useEffect(() => {
    const abort = new AbortController();
    api("videos", { signal: abort.signal })
      .then((r) => r.json())
      .then((items: Clip[]) => {
        if (!abort.signal.aborted) setClips(items);
      })
      .catch(() => {
        if (!abort.signal.aborted) fail(true);
      })
      .finally(() => {
        if (!abort.signal.aborted) wait(false);
      });
    return () => abort.abort();
  }, [revision]);
  return (
    <section className="album">
      <div className="albumTitle">
        <div>
          <button onClick={back}>
            <ArrowLeft size={17} />
            Back to search
          </button>
          <h2>
            Videos<em>.</em>
          </h2>
        </div>
        <Button
          variant="outline"
          disabled={loading}
          onClick={() => {
            fail(false);
            wait(true);
            refresh((n) => n + 1);
          }}
        >
          <RefreshCw size={17} />
          Refresh
        </Button>
      </div>
      <p role="status">
        {loading
          ? "Looking for videos in Drive…"
          : failed
            ? "Couldn’t refresh videos. Please try again."
            : clips.length
              ? clips.length +
                " videos · LRF files are camera previews. Open a video to load the full file."
              : "No videos found in this folder."}
      </p>
      {all.length > 0 && filters.controls}
      <Downloads
        key={filters.folder}
        ids={clips.map((c) => c.key)}
        videoSizes={new Map(clips.map((c) => [c.key, c.size ?? 0]))}
      >
        <div className="gridPhotos clips">
          {clips.slice(0, limit).map((clip) => {
            const ext = clip.name.split(".").pop()?.toUpperCase();
            return (
              <article key={clip.key}>
                <div className="clipFrame">
                  <Poster id={clip.key} />
                  <button
                    aria-label={"Play " + clip.name}
                    onClick={() => open(clip)}
                  >
                    <Play fill="currentColor" size={24} />
                  </button>
                  <Pick id={clip.key} label={clip.name} />
                  <span>
                    {ext === "LRF" ? "LRF preview" : ext}
                    {clip.duration ? " · " + duration(clip.duration) : ""}
                  </span>
                </div>
                <strong title={clip.name}>{clip.name}</strong>
                {clip.size !== null && <small>{fileSize(clip.size)}</small>}
                <Original id={clip.key} videoName={clip.name} />
              </article>
            );
          })}
        </div>
        {clips.length > limit && (
          <Button className="more" onClick={() => show((n) => n + 24)}>
            Show more
          </Button>
        )}
      </Downloads>
      {current && <Player clip={current} close={() => open(undefined)} />}
    </section>
  );
}
