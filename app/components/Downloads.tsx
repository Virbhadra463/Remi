import type { MediaInfo } from "./MediaFilters";
import {
  useMemo,
  useCallback,
  createContext,
  useContext,
  useState,
  type ReactNode,
} from "react";
import { Download, FileArchive } from "lucide-react";
import { download } from "../download";
import { Button } from "./Button";

const Picks = createContext<{
  selected: Set<string>;
  toggle: (id: string) => void;
} | null>(null);

function useSave(videoName?: string) {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  async function save(keys: string[], archive: boolean, bytes?: number) {
    setBusy(true);
    setStatus("Preparing download…");
    try {
      setStatus(await download(keys, archive, setStatus, videoName, bytes));
    } catch (e) {
      setStatus(
        e instanceof DOMException && e.name === "AbortError"
          ? "Save cancelled."
          : e instanceof Error && e.name === "Error"
            ? e.message
            : "Download failed. Please retry.",
      );
    } finally {
      setBusy(false);
    }
  }
  const clear = useCallback(() => setStatus(""), []);
  return { busy, status, save, clear };
}

export function Original({
  id,
  videoName,
}: {
  id: string;
  videoName?: string;
}) {
  const { busy, status, save } = useSave(videoName);
  return (
    <aside className="original">
      <button disabled={busy} onClick={() => save([id], false)}>
        <Download size={18} /> Download original
      </button>
      {status && <span role="status">{status}</span>}
    </aside>
  );
}

export function Pick({ id, label }: { id: string; label: string }) {
  const picks = useContext(Picks)!;
  return (
    <input
      type="checkbox"
      className="pick"
      aria-label={"Select " + label}
      checked={picks.selected.has(id)}
      onChange={() => picks.toggle(id)}
    />
  );
}

export function Downloads({
  photoInfo,
  videoSizes,
  confirmed = [],
  ids,
  resolveKey,
  children,
}: {
  ids: string[];
  photoInfo?: Record<string, MediaInfo> | null;
  videoSizes?: Map<string, number>;
  confirmed?: string[];
  resolveKey?: (id: string) => string;
  children: ReactNode;
}) {
  const [selected, set] = useState(new Set<string>());
  const { busy, status, save, clear } = useSave(
    videoSizes ? "Remi.zip" : undefined,
  );
  const keys = useMemo(
    () => ids.filter((id) => selected.has(id)),
    [ids, selected],
  );
  const batch = keys.length ? keys : ids;
  const bytes = useMemo(() => {
    let total = 0;
    for (const id of batch) {
      const size = videoSizes?.get(id) ?? photoInfo?.[id]?.size;
      if (!size || size < 0 || !Number.isSafeInteger(size)) return undefined;
      total += size;
    }
    return total;
  }, [batch, videoSizes, photoInfo]);
  // Progress updates should not invalidate every checkbox in a large album.
  const picks = useMemo(
    () => ({
      selected,
      toggle(id: string) {
        if (!busy) clear();
        const next = new Set(keys);
        if (!next.delete(id)) next.add(id);
        set(next);
      },
    }),
    [busy, clear, keys, selected],
  );
  return (
    <Picks.Provider value={picks}>
      {ids.length > 0 && (
        <div className="saveBar">
          <strong>
            {keys.length ? keys.length + " selected" : "Save originals"}
            {bytes !== undefined && <> &middot; {fileSize(bytes)}</>}
          </strong>
          <button
            onClick={() => {
              if (!busy) clear();
              set(keys.length ? new Set() : new Set(ids));
            }}
          >
            {keys.length ? "Clear selection" : "Select all"}
          </button>
          {confirmed.length > 0 && (
            <button
              disabled={busy}
              onClick={() => {
                clear();
                set(new Set(confirmed));
              }}
            >
              Select confirmed
            </button>
          )}
          <Button
            variant="outline"
            disabled={busy}
            onClick={() =>
              save(resolveKey ? batch.map(resolveKey) : batch, true, bytes)
            }
          >
            <FileArchive size={18} />{" "}
            {keys.length
              ? "Download selected"
              : "Download all (" + ids.length + ")"}{" "}
            · ZIP
          </Button>
          {status && <span role="status">{status}</span>}
        </div>
      )}
      {children}
    </Picks.Provider>
  );
}

export function fileSize(bytes: number) {
  return bytes >= 1073741824
    ? (bytes / 1073741824).toFixed(2) + " GiB"
    : (bytes / 1048576).toFixed(1) + " MiB";
}
