import { access, api } from "./service";

// Keys are opaque and unique to this launcher/browser session.
const MAX_CACHED = 240;
const pending = new Map<string, Promise<Blob | null>>();
const pendingVideos = new Map<string, Promise<string | null>>();
const cachedUrls = new Map<string, string>();
let activeToken: string | null = null;

function ensureScope() {
  const token = access();
  if (token !== activeToken) {
    for (const url of cachedUrls.values()) URL.revokeObjectURL(url);
    cachedUrls.clear();
    pending.clear();
    pendingVideos.clear();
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

export function getCachedPhotoUrl(id: string) {
  return readCachedUrl("photo", id);
}

export function getCachedVideoPosterUrl(id: string) {
  return readCachedUrl("video", id);
}

export function primeThumbnails(ids: string[]) {
  if (document.hidden) return;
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
  }
  const blob = await loadPhoto(id, large, signal);
  if (!large) {
    return { url: storeCachedBlob("photo", id, blob), managed: true };
  }
  return { url: URL.createObjectURL(blob), managed: false };
}

export function primeVideoPosters(ids: string[]) {
  if (document.hidden) return;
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
