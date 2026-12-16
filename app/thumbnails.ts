import { api } from "./service";

// Keys are opaque and unique to this launcher session. Hand each preload to
// its first tile once, including when the request is still in flight.
const pending = new Map<string, Promise<Blob | null>>();

export function primeThumbnails(ids: string[]) {
  if (document.hidden) return;
  const count = window.matchMedia("(max-width: 600px)").matches ? 4 : 8;
  for (const id of ids.slice(0, count)) {
    if (pending.has(id)) continue;
    const request = api("photos/" + id + "?prefetch=true", {
      signal: AbortSignal.timeout(10000),
      priority: "low",
    })
      .then((response) => (response.status === 204 ? null : response.blob()))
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
