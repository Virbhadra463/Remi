import { createContext, useContext, useState, type ReactNode } from "react";
import { Download, FileArchive } from "lucide-react";
import { download } from "../download";
import { Button } from "./Button";

const Picks = createContext<{
  selected: Set<string>;
  toggle: (id: string) => void;
} | null>(null);

function useSave() {
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState("");
  async function save(keys: string[], archive: boolean) {
    setBusy(true);
    setStatus("Preparing download…");
    try {
      setStatus(await download(keys, archive, setStatus));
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
  return { busy, status, save, clear: () => setStatus("") };
}

export function Original({ id }: { id: string }) {
  const { busy, status, save } = useSave();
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
  confirmed = [],
  ids,
  children,
}: {
  ids: string[];
  confirmed?: string[];
  children: ReactNode;
}) {
  const [selected, set] = useState(new Set<string>());
  const { busy, status, save, clear } = useSave();
  const keys = ids.filter((id) => selected.has(id));
  function toggle(id: string) {
    if (!busy) clear();
    const next = new Set(keys);
    if (!next.delete(id)) next.add(id);
    set(next);
  }
  return (
    <Picks.Provider value={{ selected, toggle }}>
      {ids.length > 0 && (
        <div className="saveBar">
          <strong>
            {keys.length ? keys.length + " selected" : "Save originals"}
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
            onClick={() => save(keys.length ? keys : ids, true)}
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
