"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Camera,
  Images,
  LockKeyhole,
  Trash2,
  Upload,
  X,
  RefreshCcw,
} from "lucide-react";
import Image from "next/image";
import { Landscape } from "./Landscape";
import { Button } from "./Button";
import { Selfie } from "./Selfie";
import { api, access, type Match } from "../service";

function Photo({
  id,
  large = false,
  alt,
}: {
  id: string;
  large?: boolean;
  alt: string;
}) {
  const node = useRef<HTMLSpanElement>(null);
  const [src, setSrc] = useState("");
  const [failed, fail] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    async function load() {
      try {
        const res = await api("photos/" + id + (large ? "?large=true" : ""), {
          signal: controller.signal,
        });
        const blob = await res.blob();
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setSrc(url);
      } catch {
        if (!controller.signal.aborted) fail(true);
      }
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          observer.disconnect();
          void load();
        }
      },
      { rootMargin: "80px" },
    );
    observer.observe(node.current!);
    return () => {
      controller.abort();
      observer.disconnect();
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, large, attempt]);
  return (
    <span className="photo" ref={node}>
      {failed ? (
        <button
          onClick={() => {
            fail(false);
            retry((x) => x + 1);
          }}
        >
          <RefreshCcw size={18} />
          Retry preview
        </button>
      ) : src ? (
        <Image
          src={src}
          fill
          unoptimized
          alt={alt}
          onError={() => fail(true)}
        />
      ) : (
        <span className="loading" role="status">
          Loading…
        </span>
      )}
    </span>
  );
}

function Viewer({
  keys,
  start,
  close,
}: {
  keys: string[];
  start: number;
  close: () => void;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [pos, go] = useState(start);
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
      <Photo
        key={keys[pos]}
        id={keys[pos]}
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

export function Album({ ready }: { ready: boolean }) {
  const [view, show] = useState<"home" | "all" | "matches">("home");
  const [all, setAll] = useState<string[]>([]);
  const [hits, setHits] = useState<Match[] | null>(null);
  const [mode, setMode] = useState<"upload" | "camera" | null>(null);
  const [open, select] = useState<number | null>(null);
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
        if (active) setAll(data);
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
  async function forget() {
    try {
      await api("search", { method: "DELETE" });
      setHits(null);
      navigate("home");
    } catch {
      warn(
        "Couldn’t remove the reference. Try again or stop the local server.",
      );
    }
  }
  const keys = view === "matches" ? (hits ?? []).map((h) => h.photo_key) : all;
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
        </nav>
      </header>
      {view === "home" ? (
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
            <Button onClick={() => setMode("upload")} disabled={!ready}>
              <Upload size={21} />
              Upload your selfie
            </Button>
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
          <p aria-live="polite">
            {loading
              ? "Opening the album…"
              : view === "matches"
                ? `${keys.length} possible matches · Check each suggestion.`
                : `${keys.length} indexed photos · From Google Drive`}
          </p>
          {!loading && !keys.length && !error && (
            <div className="empty">
              {view === "matches"
                ? "No close matches. Try another selfie in even light."
                : "No indexed photos yet. Start a batch in the organizer."}
            </div>
          )}
          <div className="gridPhotos">
            {keys.slice(0, limit).map((id, i) => (
              <article key={id}>
                <Photo id={id} alt={`Trip photo ${i + 1}`} />
                <button
                  aria-label={`Open photo ${i + 1}`}
                  onClick={() => select(i)}
                />
              </article>
            ))}
          </div>
          {limit < keys.length && (
            <Button className="more" onClick={() => setLimit((l) => l + 24)}>
              Show more <ArrowRight size={17} />
            </Button>
          )}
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
          Private album · On this PC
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
        <span className="sr-only" aria-label="Remi">
          {ready ? "API connected" : "API unavailable"}
        </span>
      </footer>
      {mode && (
        <Selfie
          camera={mode === "camera"}
          close={() => setMode(null)}
          onMatches={(data) => {
            setMode(null);
            setHits(data);
            navigate("matches");
          }}
        />
      )}
      {open !== null && (
        <Viewer start={open} keys={keys} close={() => select(null)} />
      )}
    </main>
  );
}
