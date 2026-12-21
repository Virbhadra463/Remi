import { access, api } from "./service";

export type ManifestItem = {
  id: string;
  type: "photo" | "video";
  date: string | null;
  width?: number;
  height?: number;
  thumb: string;
  folders?: [string, string][];
};

type R2Config = {
  token: string;
  userId: string;
  origin: string;
  onExpired?: () => void;
};

// Keys are opaque and unique to this launcher/browser session.
const MAX_CACHED = 240;
const pending = new Map<string, Promise<Blob | null>>();
const pendingVideos = new Map<string, Promise<string | null>>();
const pendingR2 = new Map<string, Promise<string>>();
const cachedUrls = new Map<string, string>();
let activeToken: string | null = null;
let r2: R2Config | null = null;
let r2Manifest: ManifestItem[] | null = null;
let r2Ids: Set<string> | null = null;
let refreshPromise: Promise<string | null> | null = null;

function ensureScope() {
  const token = r2 ? `r2:${r2.userId}` : access();
  if (token !== activeToken) {
    for (const url of cachedUrls.values()) URL.revokeObjectURL(url);
    cachedUrls.clear();
    pending.clear();
    pendingVideos.clear();
    pendingR2.clear();
    activeToken = token;
  }
  return token || "";
}

function cacheKey(kind: "photo" | "video", id: string) {
  return `${ensureScope()}:${kind}:${id}`;
}

function readCachedUrl(kind: "photo" | "video", id: string) {
  const key = cacheKey(kind, id);
  const url = cachedUrls.get(key);
  if (url) {
    cachedUrls.delete(key);
    cachedUrls.set(key, url);
  }
  return url;
}

function storeCachedBlob(kind: "photo" | "video", id: string, blob: Blob) {
  const key = cacheKey(kind, id);
  const existing = cachedUrls.get(key);
  if (existing) {
    cachedUrls.delete(key);
    cachedUrls.set(key, existing);
    return existing;
  }
  const url = URL.createObjectURL(blob);
  cachedUrls.set(key, url);
  while (cachedUrls.size > MAX_CACHED) {
    const oldest = cachedUrls.keys().next().value;
    if (!oldest) break;
    const oldUrl = cachedUrls.get(oldest);
    cachedUrls.delete(oldest);
    if (oldUrl) URL.revokeObjectURL(oldUrl);
  }
  return url;
}

export function initR2Thumbs(config: R2Config) {
  r2 = config;
  r2Manifest = null;
  r2Ids = null;
}

export function hasR2Thumbs() {
  return r2 !== null;
}

export function isR2Item(id: string) {
  return r2Ids?.has(id) ?? false;
}

export function getR2Manifest() {
  return r2Manifest;
}

export async function clearUserThumbCache(userId?: string) {
  const target = userId || r2?.userId;
  for (const url of cachedUrls.values()) URL.revokeObjectURL(url);
  cachedUrls.clear();
  pending.clear();
  pendingVideos.clear();
  pendingR2.clear();
  r2 = null;
  r2Manifest = null;
  r2Ids = null;
  if (typeof caches !== "undefined") {
    if (target) {
      await caches.delete(`remi-thumbs-${target}`).catch(() => { });
    } else {
      const names = await caches.keys().catch(() => [] as string[]);
      await Promise.all(
        names
          .filter((n) => n.startsWith("remi-thumbs-"))
          .map((n) => caches.delete(n).catch(() => { })),
      );
    }
  }
  if (typeof localStorage !== "undefined" && target) {
    localStorage.removeItem(`remi.manifest.etag.${target}`);
    localStorage.removeItem(`remi.manifest.data.${target}`);
  }
}

async function refreshR2Token(): Promise<string | null> {
  if (!r2) return null;
  if (!refreshPromise) {
    refreshPromise = fetch("/api/thumb-token", {
      cache: "no-store",
      redirect: "error",
    })
      .then(async (res) => {
        if (!res.ok) return null;
        const data = (await res.json()) as { token?: string };
        if (data.token && r2) {
          r2 = { ...r2, token: data.token };
          return data.token;
        }
        return null;
      })
      .catch(() => null)
      .finally(() => {
        refreshPromise = null;
      });
  }
  return refreshPromise;
}

async function fetchR2WithAuth(
  path: string,
  init: RequestInit = {},
): Promise<Response> {
  if (!r2) throw Error("r2_not_configured");
  const sep = path.includes("?") ? "&" : "?";
  let res = await fetch(`${r2.origin}${path}${sep}t=${encodeURIComponent(r2.token)}`, {
    ...init,
    mode: "cors",
    referrerPolicy: "no-referrer",
  });
  if (res.status === 401) {
    const nextToken = await refreshR2Token();
    if (nextToken && r2) {
      res = await fetch(
        `${r2.origin}${path}${sep}t=${encodeURIComponent(nextToken)}`,
        {
          ...init,
          mode: "cors",
          referrerPolicy: "no-referrer",
        },
      );
    }
    if (res.status === 401) {
      const uid = r2?.userId;
      const onExpired = r2?.onExpired;
      await clearUserThumbCache(uid);
      onExpired?.();
      throw Error("unauthorized");
    }
  }
  return res;
}

export async function loadR2Manifest(): Promise<ManifestItem[]> {
  if (!r2) return [];
  if (r2Manifest) return r2Manifest;
  const started = performance.now();
  const etagKey = `remi.manifest.etag.${r2.userId}`;
  const dataKey = `remi.manifest.data.${r2.userId}`;
  const prevEtag = localStorage.getItem(etagKey);
  const headers: Record<string, string> = {};
  if (prevEtag) headers["If-None-Match"] = prevEtag;

  const res = await fetchR2WithAuth("/manifest.json", { headers });
  let items: ManifestItem[];
  let fromCache = false;
  if (res.status === 304) {
    const saved = localStorage.getItem(dataKey);
    if (saved) {
      items = JSON.parse(saved) as ManifestItem[];
      fromCache = true;
    } else {
      const fresh = await fetchR2WithAuth("/manifest.json");
      if (!fresh.ok) throw Error("manifest_unavailable");
      items = (await fresh.json()) as ManifestItem[];
      const etag = fresh.headers.get("ETag");
      if (etag) localStorage.setItem(etagKey, etag);
      localStorage.setItem(dataKey, JSON.stringify(items));
    }
  } else {
    if (!res.ok) throw Error("manifest_unavailable");
    items = (await res.json()) as ManifestItem[];
    const etag = res.headers.get("ETag");
    if (etag) localStorage.setItem(etagKey, etag);
    localStorage.setItem(dataKey, JSON.stringify(items));
  }
  r2Manifest = items;
  r2Ids = new Set(items.map((item) => item.id));
  console.debug("[remi-thumbs] manifest", {
    ms: Math.round(performance.now() - started),
    count: items.length,
    cached: fromCache,
  });
  return items;
}

async function openThumbCache(): Promise<Cache | null> {
  if (!r2 || typeof caches === "undefined") return null;
  try {
    return await caches.open(`remi-thumbs-${r2.userId}`);
  } catch {
    return null;
  }
}

export async function loadR2ThumbUrl(
  kind: "photo" | "video",
  id: string,
  signal?: AbortSignal,
): Promise<string> {
  const hot = readCachedUrl(kind, id);
  if (hot) return hot;
  const inflight = pendingR2.get(id);
  if (inflight) return inflight;

  const task = (async () => {
    const started = performance.now();
    const stableKey = `https://remi.local/t/${id}.webp`;
    const cache = await openThumbCache();
    if (cache) {
      const hit = await cache.match(stableKey);
      if (hit) {
        const blob = await hit.blob();
        console.debug("[remi-thumbs] cache-hit", {
          id,
          ms: Math.round(performance.now() - started),
        });
        return storeCachedBlob(kind, id, blob);
      }
    }
    const res = await fetchR2WithAuth(`/t/${id}.webp`, { signal });
    if (!res.ok) throw Error("thumb_unavailable");
    if (cache) {
      await cache.put(stableKey, res.clone()).catch(() => { });
    }
    const blob = await res.blob();
    console.debug("[remi-thumbs] network", {
      id,
      ms: Math.round(performance.now() - started),
    });
    return storeCachedBlob(kind, id, blob);
  })().finally(() => {
    if (pendingR2.get(id) === task) pendingR2.delete(id);
  });

  pendingR2.set(id, task);
  return task;
}

export function primeR2Thumbnails(
  kind: "photo" | "video",
  ids: string[],
) {
  if (!r2 || document.hidden) return;
  const count = window.matchMedia("(max-width: 600px)").matches ? 4 : 8;
  for (const id of ids.slice(0, count)) {
    if (readCachedUrl(kind, id) || pendingR2.has(id)) continue;
    void loadR2ThumbUrl(kind, id, AbortSignal.timeout(10000)).catch(() => { });
  }
}

export function getCachedPhotoUrl(id: string) {
  return readCachedUrl("photo", id);
}

export function getCachedVideoPosterUrl(id: string) {
  return readCachedUrl("video", id);
}

export function primeThumbnails(ids: string[]) {
  if (document.hidden) return;
  if (r2) {
    primeR2Thumbnails("photo", ids);
    return;
  }
  const count = window.matchMedia("(max-width: 600px)").matches ? 4 : 8;
  for (const id of ids.slice(0, count)) {
    if (readCachedUrl("photo", id) || pending.has(id)) continue;
    const request = api("photos/" + id + "?prefetch=true", {
      signal: AbortSignal.timeout(10000),
      priority: "low",
    })
      .then(async (response) => {
        if (response.status === 204) return null;
        const blob = await response.blob();
        storeCachedBlob("photo", id, blob);
        return blob;
      })
      .catch(() => null);
    pending.set(id, request);
    window.setTimeout(() => {
      if (pending.get(id) === request) pending.delete(id);
    }, 20000);
  }
}

export async function loadPhoto(
  id: string,
  large: boolean,
  signal: AbortSignal,
) {
  if (!large) {
    const request = pending.get(id);
    if (request) {
      pending.delete(id);
      const blob = await request;
      if (blob) return blob;
    }
  }
  const response = await api("photos/" + id + (large ? "?large=true" : ""), {
    signal,
    priority: large ? "high" : "auto",
  });
  return response.blob();
}

export async function loadPhotoUrl(
  id: string,
  large: boolean,
  signal: AbortSignal,
): Promise<{ url: string; managed: boolean }> {
  if (!large) {
    const cached = readCachedUrl("photo", id);
    if (cached) return { url: cached, managed: true };
    if (r2 && isR2Item(id)) {
      return { url: await loadR2ThumbUrl("photo", id, signal), managed: true };
    }
  }
  const blob = await loadPhoto(id, large, signal);
  if (!large) {
    return { url: storeCachedBlob("photo", id, blob), managed: true };
  }
  return { url: URL.createObjectURL(blob), managed: false };
}

export function primeVideoPosters(ids: string[]) {
  if (document.hidden) return;
  if (r2) {
    primeR2Thumbnails("video", ids);
    return;
  }
  const count = window.matchMedia("(max-width: 600px)").matches ? 4 : 8;
  for (const id of ids.slice(0, count)) {
    if (readCachedUrl("video", id) || pendingVideos.has(id)) continue;
    const request = api("videos/" + id, {
      signal: AbortSignal.timeout(10000),
      priority: "low",
    })
      .then(async (response) => {
        const blob = await response.blob();
        return storeCachedBlob("video", id, blob);
      })
      .catch(() => null)
      .finally(() => {
        if (pendingVideos.get(id) === request) pendingVideos.delete(id);
      });
    pendingVideos.set(id, request);
  }
}

export async function loadVideoPosterUrl(id: string, signal: AbortSignal) {
  const cached = readCachedUrl("video", id);
  if (cached) return cached;
  if (r2 && isR2Item(id)) {
    return loadR2ThumbUrl("video", id, signal);
  }
  const inflight = pendingVideos.get(id);
  if (inflight) {
    const url = await inflight;
    if (url) return url;
  }
  const response = await api("videos/" + id, {
    signal,
    priority: "auto",
  });
  const blob = await response.blob();
  return storeCachedBlob("video", id, blob);
}
