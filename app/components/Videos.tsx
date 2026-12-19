"use client";

import Image from "next/image";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ExternalLink,
  Film,
  RefreshCcw,
  RefreshCw,
} from "lucide-react";
import { access, api } from "../service";
import {
  getCachedVideoPosterUrl,
  hasR2Thumbs,
  loadR2Manifest,
  loadVideoPosterUrl,
  primeVideoPosters,
} from "../thumbnails";
import { ShowMore } from "./ShowMore";
import { Button } from "./Button";
import { useMediaFilters, type MediaInfo } from "./MediaFilters";
import { Downloads, Original, Pick, fileSize } from "./Downloads";

type Clip = {
  info: MediaInfo;
  key: string;
  name: string;
  duration: number | null;
  size: number | null;
  drive_url: string;
};

function duration(ms: number) {
  const seconds = Math.floor(ms / 1000);
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}

function Poster({ id }: { id: string }) {
  const ref = useRef<HTMLDivElement>(null);
  const cached = getCachedVideoPosterUrl(id);
  const [url, setUrl] = useState("");
  const displayUrl = url || cached || "";
  const [failed, fail] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (cached) return;
    const abort = new AbortController();
    const observer = new IntersectionObserver(
      (entries) => {
        if (!entries.some((e) => e.isIntersecting)) return;
        observer.disconnect();
        loadVideoPosterUrl(id, abort.signal)
          .then((src) => {
            if (!abort.signal.aborted) setUrl(src);
          })
          .catch(() => {
            if (!abort.signal.aborted) fail(true);
          });
      },
      { rootMargin: "320px 0px" },
    );
    observer.observe(ref.current!);
    return () => {
      observer.disconnect();
      abort.abort();
    };
  }, [id, attempt, cached]);
  return (
    <div ref={ref} className="clipPoster">
      {failed ? (
        <button
          type="button"
          onClick={() => {
            fail(false);
            retry((n) => n + 1);
          }}
        >
          <RefreshCcw size={18} />
          Retry preview
        </button>
      ) : displayUrl ? (
        <Image
          unoptimized
          fill
          src={displayUrl}
          alt=""
          onError={() => fail(true)}
        />
      ) : (
        <Film size={38} />
      )}
    </div>
  );
}

export function Videos({
  back,
  renderReady = true,
}: {
  back: () => void;
  renderReady?: boolean;
}) {
  const [all, setClips] = useState<Clip[]>([]);
  const filters = useMediaFilters(
    Object.fromEntries(
      all.map((c) => [c.key, c.info ?? { folders: [], date: null }]),
    ),
  );
  const clips = filters.apply(all, (c) => c.key);
  const [revision, refresh] = useState(0);
  const [loading, wait] = useState(true);
  const [failed, fail] = useState(false);
  const [limit, show] = useState(24);
  useEffect(() => {
    const abort = new AbortController();
    if (hasR2Thumbs()) {
      let hasManifestVideos = false;
      loadR2Manifest()
        .then((items) => {
          if (abort.signal.aborted) return;
          const vids: Clip[] = items
            .filter((item) => item.type === "video")
            .map((item) => ({
              info: { folders: [], date: item.date },
              key: item.id,
              name: item.id + ".mp4",
              duration: null,
              size: null,
              drive_url: `https://drive.google.com/file/d/${item.id}/view`,
            }));
          if (vids.length > 0) {
            hasManifestVideos = true;
            setClips(vids);
            primeVideoPosters(vids.map((c) => c.key));
            wait(false);
          }
        })
        .catch(() => {});
      if (renderReady && access()) {
        api("videos", { signal: abort.signal })
          .then((r) => r.json())
          .then((items: Clip[]) => {
            if (!abort.signal.aborted) {
              fail(false);
              setClips(items);
              primeVideoPosters(items.map((c) => c.key));
            }
          })
          .catch(() => {
            if (!abort.signal.aborted && !hasManifestVideos) fail(true);
          })
          .finally(() => {
            if (!abort.signal.aborted) wait(false);
          });
      }
      return () => abort.abort();
    }
    api("videos", { signal: abort.signal })
      .then((r) => r.json())
      .then((items: Clip[]) => {
        if (!abort.signal.aborted) {
          setClips(items);
          primeVideoPosters(items.map((c) => c.key));
        }
      })
      .catch(() => {
        if (!abort.signal.aborted) fail(true);
      })
      .finally(() => {
        if (!abort.signal.aborted) wait(false);
      });
    return () => abort.abort();
  }, [revision, renderReady]);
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
                " videos · LRF files are camera previews. Videos open in Google Drive in a new tab."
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
                  <a
                    href={clip.drive_url}
                    target="_blank"
                    rel="noopener noreferrer"
                    aria-label={
                      "Open " + clip.name + " in Google Drive (new tab)"
                    }
                    title="Open in Google Drive (new tab)"
                  >
                    <ExternalLink size={26} />
                  </a>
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
        {clips.length > limit && <ShowMore limit={limit} expand={show} />}
      </Downloads>
    </section>
  );
}
