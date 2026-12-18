import { api } from "./service";

type Picker = (options: { suggestedName: string }) => Promise<{
  createWritable(): Promise<WritableStream<Uint8Array>>;
}>;

function saveBlob(blob: Blob, name: string) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}

export async function download(
  keys: string[],
  archive: boolean,
  progress: (text: string) => void,
  videoName?: string,
  totalBytes?: number,
) {
  const picker = (window as Window & { showSaveFilePicker?: Picker })
    .showSaveFilePicker;
  const file =
    (archive || videoName) && picker
      ? await picker.call(window, {
          suggestedName: archive ? "Remi.zip" : videoName!,
        })
      : null;
  const started = performance.now();
  const response = await api(videoName ? "videos/download" : "download", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ keys, archive }),
  });
  if (!archive) {
    if (file && response.body) {
      await response.body.pipeTo(await file.createWritable());
      return "Original saved.";
    }
    const name = response.headers
      .get("content-disposition")
      ?.split("UTF-8''")[1];
    saveBlob(await response.blob(), decodeURIComponent(name || "photo.bin"));
    return "Original ready. Check your downloads.";
  }
  if (!response.body) throw Error("No ZIP received.");
  let size = 0;
  const decoder = new TextDecoder();
  let lastUpdate = -Infinity;
  let tail = "";
  let missing = 0;
  const stream = response.body.pipeThrough(
    new TransformStream<Uint8Array, Uint8Array>({
      transform(chunk, controller) {
        size += chunk.length;
        const now = performance.now();
        if (now - lastUpdate >= 400) {
          lastUpdate = now;
          let message = "Saving ZIP - " + (size / 1048576).toFixed(1) + " MiB";
          if (totalBytes && size > 0) {
            // ZIP records add overhead, and missing files may reduce the final size.
            // Reserve completion for a verified terminal marker and successful save.
            const percent = Math.min(99, Math.floor((100 * size) / totalBytes));
            message += " - " + percent + "%";
            const elapsed = (now - started) / 1000;
            if (elapsed >= 1 && size >= 262144 && size < totalBytes) {
              const left = Math.ceil(((totalBytes - size) * elapsed) / size);
              message +=
                " - about " +
                (left < 60 ? left + "s" : Math.ceil(left / 60) + " min") +
                " left";
            }
          }
          progress(message);
        }
        tail = (tail + decoder.decode(chunk.subarray(-32))).slice(-32);
        controller.enqueue(chunk);
      },
      flush() {
        const count = tail.match(/Remi missing=(\d+)$/);
        if (!count) throw Error("Incomplete ZIP. Please retry.");
        missing = Number(count[1]);
      },
    }),
  );
  if (file) await stream.pipeTo(await file.createWritable());
  else
    saveBlob(
      await new Response(stream, {
        headers: { "Content-Type": "application/zip" },
      }).blob(),
      "Remi.zip",
    );
  return missing
    ? keys.length -
        missing +
        " saved, " +
        missing +
        " unavailable. See Unavailable.txt in the ZIP."
    : "ZIP ready with " +
        keys.length +
        " original" +
        (keys.length === 1 ? "." : "s.");
}
