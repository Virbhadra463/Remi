"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Camera,
  Images,
  Film,
  LockKeyhole,
  Trash2,
  Upload,
  X,
} from "lucide-react";
import { Photo } from "./Photo";
import { Downloads, Original, Pick } from "./Downloads";
import { ReviewBoard } from "./ReviewBoard";
import { Landscape } from "./Landscape";
import { ShowMore } from "./ShowMore";
import { Button } from "./Button";
import { Selfie } from "./Selfie";
import { Videos } from "./Videos";
import { useMediaFilters, type MediaInfo } from "./MediaFilters";
import { api, access, type Match } from "../service";
import {
  clearUserThumbCache,
  hasR2Thumbs,
  loadR2Manifest,
  primeThumbnails,
} from "../thumbnails";

function Viewer({
  keys,
  start,
  resolveKey,
  close,
}: {
  keys: string[];
  start: number;
  resolveKey?: (id: string) => string;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [pos, go] = useState(start);
  const activeKey = resolveKey ? resolveKey(keys[pos]) : keys[pos];
  function step(by: number) {
    go((i) => (i + by + keys.length) % keys.length);
  }
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      className="viewer"
      aria-label="Full photo"
      onCancel={close}
      onKeyDown={(e) => {
        if (e.key === "ArrowRight") step(1);
        if (e.key === "ArrowLeft") step(-1);
      }}
    >
      <button aria-label="Close photo" className="close" onClick={close}>
        <X />
      </button>
      <Original key={"save-" + activeKey} id={activeKey} />
      <Photo
        key={activeKey}
        id={activeKey}
        large
        alt={`Trip photo ${pos + 1}`}
      />
      <div>
        <button aria-label="Previous photo" onClick={() => step(-1)}>
          <ChevronLeft />
        </button>
        {pos + 1} / {keys.length}
        <button aria-label="Next photo" onClick={() => step(1)}>
          <ChevronRight />
        </button>
      </div>
    </dialog>
  );
}

export function Album({
  ready,
  hosted = false,
  trusted = false,
  renderReady = true,
}: {
  ready: boolean;
  hosted?: boolean;
  trusted?: boolean;
  renderReady?: boolean;
}) {
  const [view, show] = useState<"home" | "all" | "matches" | "videos">("home");
  const [all, setAll] = useState<string[]>([]);
  const [renderKeyMap, setRenderKeyMap] = useState<Map<string, string> | null>(
    null,
  );
  const [searchId, newSearch] = useState(0);
  const [hits, setHits] = useState<Match[] | null>(null);
  const [checks, setChecks] = useState(0);
  const [mode, setMode] = useState<"upload" | "camera" | null>(null);
  const [open, select] = useState<{ index: number; keys: string[] } | null>(
    null,
  );
  const [info, setInfo] = useState<Record<string, MediaInfo> | null>(null);
  const [detailsFailed, setDetailsFailed] = useState(false);
  const [retry, reload] = useState(0);
  const allFilters = useMediaFilters(info ?? {});
  const matchFilters = useMediaFilters(info ?? {}, true);
  const filters = view === "matches" ? matchFilters : allFilters;
  const [error, warn] = useState("");
  const [loading, setLoading] = useState(true);
  const [limit, setLimit] = useState(24);
  function navigate(to: typeof view) {
    show(to);
    setLimit(24);
    window.scrollTo(0, 0);
  }
  useEffect(() => {
    let active = true;
    if (hasR2Thumbs()) {
      loadR2Manifest()
        .then((items) => {
          if (!active) return;
          const photos = items.filter((item) => item.type === "photo");
          const ids = photos.map((item) => item.id);
          setAll(ids);
          setInfo(
            Object.fromEntries(
              photos.map((item) => [
                item.id,
                { date: item.date, folders: item.folders ?? [] },
              ]),
            ),
          );
          primeThumbnails(ids);
        })
        .catch((e) => {
          if (active) warn(e.message);
        })
        .finally(() => {
          if (active) setLoading(false);
        });
      return () => {
        active = false;
      };
    }
    if (access()) {
      api("search")
        .then((r) => r.json())
        .then((data) => {
          if (active) setHits(data);
        })
        .catch(() => {});
    }
    api("photos")
      .then((r) => r.json())
      .then((data) => {
        if (active) {
          setAll(data);
          primeThumbnails(data);
        }
      })
      .catch((e) => {
        if (active) warn(e.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, []);
  useEffect(() => {
    if (!hasR2Thumbs() || !renderReady || !access()) return;
    let active = true;
    api("search")
      .then((r) => r.json())
      .then((data) => {
        if (active) setHits(data);
      })
      .catch(() => {});
    if (all.length > 0) {
      api("photos")
        .then((r) => r.json())
        .then((renderKeys: string[]) => {
          if (!active || renderKeys.length !== all.length) return;
          const map = new Map(all.map((fileId, i) => [fileId, renderKeys[i]]));
          setRenderKeyMap(map);
          api("photos/details")
            .then((r) => r.json())
            .then((details: Record<string, MediaInfo>) => {
              if (!active) return;
              setInfo((prev) => {
                const next: Record<string, MediaInfo> = { ...(prev ?? {}) };
                for (const fileId of all) {
                  const key = map.get(fileId);
                  if (key && details[key]) {
                    next[fileId] = details[key];
                  }
                }
                return next;
              });
            })
            .catch(() => {
              if (active) setDetailsFailed(true);
            });
        })
        .catch(() => {});
    }
    return () => {
      active = false;
    };
  }, [renderReady, all]);
  useEffect(() => {
    if (hasR2Thumbs() || !all.length) return;
    const abort = new AbortController();
    api("photos/details", { signal: abort.signal })
      .then((r) => r.json())
      .then((data) => {
        if (!abort.signal.aborted) setInfo(data);
      })
      .catch(() => {
        if (!abort.signal.aborted) setDetailsFailed(true);
      });
    return () => abort.abort();
  }, [all, retry]);
  async function forget() {
    try {
      await api("search", { method: "DELETE" });
      setHits(null);
      navigate("home");
    } catch {
      warn("Couldn’t remove the reference. Please try again.");
    }
  }
  const scope = (data: Match[]) => matchFilters.apply(data, (m) => m.photo_key);
  const shown = scope(hits ?? []);
  const keys =
    view === "matches"
      ? shown.map((h) => h.photo_key)
      : allFilters.apply(all, (k) => k);
  const toRenderKey = (id: string) =>
    view === "matches" ? id : (renderKeyMap?.get(id) ?? id);
  return (
    <main>
      <header className="mast">
        <button
          className="brand"
          aria-label="Remi home"
          onClick={() => navigate("home")}
        >
          remi<span>.</span>
        </button>
        <nav aria-label="Album">
          <button
            aria-current={view === "home" ? "page" : undefined}
            onClick={() => navigate("home")}
          >
            Find me
          </button>
          {hits && (
            <button
              aria-current={view === "matches" ? "page" : undefined}
              onClick={() => navigate("matches")}
            >
              Matches
            </button>
          )}
          <button
            aria-current={view === "all" ? "page" : undefined}
            onClick={() => navigate("all")}
          >
            <Images size={18} />
            All photos {all.length > 0 && <b>{all.length}</b>}
          </button>
          <button
            aria-current={view === "videos" ? "page" : undefined}
            onClick={() => navigate("videos")}
          >
            <Film size={18} />
            Videos
          </button>
        </nav>
      </header>
      {view === "videos" ? (
        <Videos renderReady={renderReady} back={() => navigate("home")} />
      ) : view === "home" ? (
        <section className="hero">
          <div className="story">
            <div className="eyebrow">
              <span />
              THE TRIP COLLECTION
            </div>
            <h1>
              Find your
              <br />
              <em>memories.</em>
            </h1>
            <p>One selfie to find the trip photos you’re in.</p>
            {trusted && hits ? (
              <Button onClick={() => navigate("matches")}>
                <Images size={21} />
                View my matches
              </Button>
            ) : (
              <Button onClick={() => setMode("upload")} disabled={!ready}>
                <Upload size={21} />
                Upload your selfie
              </Button>
            )}
            <Button
              variant="plain"
              disabled={!ready}
              onClick={() => setMode("camera")}
            >
              <Camera size={20} />
              Record a short video
            </Button>
          </div>
          <Landscape />
        </section>
      ) : (
        <section className="album">
          <div className="albumTitle">
            <div>
              <button onClick={() => navigate("home")}>
                <ArrowLeft size={17} />
                Back to search
              </button>
              <h2>
                {view === "matches" ? "Your matches" : "All photos"}
                <em>.</em>
              </h2>
            </div>
            <Button variant="outline" onClick={() => setMode("upload")}>
              <Upload size={17} />
              New selfie
            </Button>
          </div>
          {info ? (
            filters.controls
          ) : detailsFailed ? (
            <p>
              Folder and date information unavailable.{" "}
              <button
                onClick={() => {
                  setDetailsFailed(false);
                  reload((n) => n + 1);
                }}
              >
                Retry
              </button>
            </p>
          ) : (
            all.length > 0 && <p role="status">Loading folders and dates…</p>
          )}
          <Downloads
            key={view + searchId + filters.folder}
            ids={keys}
            photoInfo={info}
            resolveKey={toRenderKey}
            confirmed={
              view === "matches"
                ? shown
                    ?.filter((h) => h.kind === "confirmed" || h.kind === "auto")
                    .map((h) => h.photo_key)
                : undefined
            }
          >
            {view === "matches" && hits ? (
              <ReviewBoard
                key={searchId}
                hits={shown}
                scope={scope}
                update={setHits}
                checks={checks}
                onCheck={() => setChecks((n) => n + 1)}
              />
            ) : (
              <>
                <p aria-live="polite">
                  {loading
                    ? "Opening the album…"
                    : `${keys.length} indexed photos · From Google Drive`}
                </p>
                {!loading && !keys.length && !error && (
                  <div className="empty">
                    {filters.folder
                      ? "No photos in this folder."
                      : "No indexed photos yet. Start a batch in the organizer."}
                  </div>
                )}
                <div className="gridPhotos">
                  {keys.slice(0, limit).map((id, i) => (
                    <article key={id}>
                      <Photo id={id} alt={`Trip photo ${i + 1}`} />
                      <button
                        aria-label={`Open photo ${i + 1}`}
                        onClick={() => select({ index: i, keys })}
                      />
                      <Pick id={id} label={`photo ${i + 1}`} />
                    </article>
                  ))}
                </div>
                {limit < keys.length && (
                  <ShowMore limit={limit} expand={setLimit} />
                )}
              </>
            )}
          </Downloads>
        </section>
      )}
      {(!ready || error) && (
        <p className="notice" role="alert">
          {!ready ? "API unavailable" : error}
        </p>
      )}
      <footer>
        <span>
          <LockKeyhole size={15} />
          {hosted ? "Trip album · Signed in" : "Private album · On this PC"}
        </span>
        {hits ? (
          <button onClick={forget}>
            <Trash2 size={16} />
            Delete my face reference
          </button>
        ) : (
          <button onClick={() => navigate("all")}>
            Browse the album <ArrowRight size={17} />
          </button>
        )}
        {hosted && (
          <button
            onClick={async () => {
              try {
                if (trusted) {
                  const res = await fetch("/device-session", {
                    method: "POST",
                    headers: { "Content-Type": "application/json" },
                    body: JSON.stringify({ action: "logout" }),
                    redirect: "error",
                  });
                  if (!res.ok) throw Error();
                } else await api("session", { method: "DELETE" });
                await clearUserThumbCache();
                location.reload();
              } catch {
                warn("Couldn’t sign out. Check your connection and try again.");
              }
            }}
          >
            Sign out
          </button>
        )}
        <span className="sr-only" aria-label="Remi">
          {ready ? "API connected" : "API unavailable"}
        </span>
      </footer>
      {mode && (
        <Selfie
          hosted={hosted}
          trusted={trusted}
          camera={mode === "camera"}
          close={() => setMode(null)}
          onMatches={(data) => {
            setMode(null);
            newSearch((id) => id + 1);
            setHits(data);
            setChecks(0);
            navigate("matches");
          }}
        />
      )}
      {open !== null && (
        <Viewer
          start={open.index}
          keys={open.keys}
          resolveKey={toRenderKey}
          close={() => select(null)}
        />
      )}
    </main>
  );
}
