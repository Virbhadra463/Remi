import { useState } from "react";
import { FolderOpen, ArrowUpDown } from "lucide-react";

export type MediaInfo = {
  size?: number | null;
  folders: [string, string][];
  date: string | null;
};
type Sort = "rank" | "newest" | "oldest";

export function useMediaFilters(
  info: Record<string, MediaInfo>,
  ranked = false,
) {
  const [folder, choose] = useState("");
  const [order, sort] = useState<Sort>(ranked ? "rank" : "newest");
  const options = new Map<string, string>();
  const dates = new Map<string, number>();
  for (const [key, row] of Object.entries(info)) {
    let path = "";
    for (const [id, name] of row.folders) {
      path = path ? path + " / " + name : name;
      options.set(id, path);
    }
    const stamp = Date.parse(row.date ?? "");
    if (Number.isFinite(stamp)) dates.set(key, stamp);
  }
  function apply<T>(items: T[], key: (item: T) => string) {
    const filtered = items.filter(
      (item) =>
        !folder || info[key(item)]?.folders.some(([id]) => id === folder),
    );
    if (order === "rank") return filtered;
    return filtered.sort((a, b) => {
      const x = dates.get(key(a)),
        y = dates.get(key(b));
      if (x === undefined) return y === undefined ? 0 : 1;
      if (y === undefined) return -1;
      return order === "newest" ? y - x : x - y;
    });
  }
  const controls = (
    <div className="mediaFilters">
      <label>
        <FolderOpen size={18} />
        Folder
        <select
          aria-label="Drive folder"
          value={folder}
          onChange={(e) => choose(e.target.value)}
        >
          <option value="">All folders</option>
          {folder && !options.has(folder) && (
            <option value={folder}>Folder unavailable</option>
          )}
          {[...options]
            .sort((a, b) =>
              a[1].localeCompare(b[1], undefined, { numeric: true }),
            )
            .map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
        </select>
      </label>
      <label>
        <ArrowUpDown size={18} />
        Order
        <select
          aria-label="Sort order"
          value={order}
          onChange={(e) => sort(e.target.value as Sort)}
        >
          {ranked && <option value="rank">Best match</option>}
          <option value="newest">Newest first</option>
          <option value="oldest">Oldest first</option>
        </select>
      </label>
    </div>
  );
  return { folder, order, apply, controls };
}
