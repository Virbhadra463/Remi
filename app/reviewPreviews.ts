import { useEffect, useState, useSyncExternalStore } from "react";
import { api } from "./service";

export const LOOKAHEAD = 12;
const CONCURRENT = 3; // Matches FastAPI's full-size processing slots.

type Entry = {
  controller: AbortController;
  image?: HTMLImageElement | null;
  url?: string;
  completed?: number;
};

// One queue per open dialog. Only decoded images can become the review target.
class ReviewPreviews {
  private entries = new Map<string, Entry>();
  private order: string[] = [];
  private listeners = new Set<() => void>();

  subscribe = (listener: () => void) => {
    this.listeners.add(listener);
    return () => {
      this.listeners.delete(listener);
    };
  };

  get(id: string) {
    const entry = this.entries.get(id);
    if (
      id !== this.order[0] &&
      (entry?.image === null ||
        (entry?.completed && performance.now() - entry.completed > 120000))
    )
      return undefined;
    return entry?.image;
  }

  private notify() {
    for (const listener of this.listeners) listener();
  }

  private discard(id: string) {
    const entry = this.entries.get(id);
    if (!entry) return;
    this.entries.delete(id);
    entry.controller.abort();
    if (entry.url) URL.revokeObjectURL(entry.url);
  }

  setOrder(ids: string[]) {
    const previous = this.order[0];
    this.order = [...new Set(ids)].slice(0, LOOKAHEAD + 1);
    for (const [id, entry] of this.entries) {
      const promoted = id === this.order[0] && id !== previous;
      if (
        !this.order.includes(id) ||
        (promoted &&
          (entry.image === null ||
            (entry.completed && performance.now() - entry.completed > 120000)))
      ) {
        this.discard(id);
      }
    }
    this.pump();
    this.notify();
  }

  retry = () => {
    this.discard(this.order[0]);
    this.pump();
    this.notify();
  };

  private pump() {
    let active = 0;
    for (const entry of this.entries.values()) {
      if (entry.image === undefined) active++;
    }
    for (const id of this.order) {
      if (active >= CONCURRENT) break;
      if (this.entries.has(id)) continue;
      const entry: Entry = { controller: new AbortController() };
      this.entries.set(id, entry);
      active++;
      void this.fetch(id, entry);
    }
  }

  private async fetch(id: string, entry: Entry) {
    const signal = entry.controller.signal;
    try {
      const res = await api("photos/" + id + "?large=true", {
        signal,
        priority: id === this.order[0] ? "high" : "low",
      });
      const blob = await res.blob();
      if (signal.aborted) return;
      const image = new Image();
      entry.url = URL.createObjectURL(blob);
      image.src = entry.url;
      await image.decode();
      if (signal.aborted) return;
      entry.image = image;
      entry.completed = performance.now();
    } catch {
      if (signal.aborted) return;
      entry.image = null;
    }
    if (id === this.order[0]) this.notify();
    this.pump();
  }

  clear = () => {
    this.order = [];
    for (const id of this.entries.keys()) this.discard(id);
  };
}

export function useReviewPreview(ids: string[]) {
  const [queue] = useState(() => new ReviewPreviews());
  useEffect(() => queue.clear, [queue]);
  useEffect(() => queue.setOrder(ids), [queue, ids]);
  const image = useSyncExternalStore(
    queue.subscribe,
    () => queue.get(ids[0]),
    () => undefined,
  );
  return { image, retry: queue.retry };
}
