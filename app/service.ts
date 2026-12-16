export type Match = {
  photo_key: string;
  similarity: number;
  box: [number, number, number, number];
};
const messages: Record<string, string> = {
  no_face: "No face found. Try a brighter, front-facing photo.",
  multiple_faces: "Choose a selfie with just you in the frame.",
  unreadable_selfie: "That image couldn’t be opened. Try a JPEG or PNG.",
  selfie_too_large: "Choose an image under 12 MB.",
  unsupported_type: "Choose a JPEG, PNG, WebP or HEIC photo.",
  offline: "Remi is offline. Reopen Remi-Gallery.cmd.",
  index_missing: "Run the organizer to index a test batch first.",
};
export function access() {
  const hash = location.hash.slice(1);
  if (/^[A-Za-z0-9_-]{43}$/.test(hash)) {
    sessionStorage.setItem("remi.session", hash);
    history.replaceState(null, "", location.pathname);
  }
  return sessionStorage.getItem("remi.session");
}
export async function api(path: string, options: RequestInit = {}) {
  const token = access();
  if (!token)
    throw Error(
      "Open Remi-Gallery.cmd on your PC to access this private album.",
    );
  const headers = new Headers(options.headers);
  headers.set("Authorization", "Bearer " + token);
  const response = await fetch("/api/remi/" + path, {
    ...options,
    headers,
    cache: "no-store",
  });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw Error(
      messages[body.detail] ||
        ([401, 403].includes(response.status)
          ? "Reopen Remi-Gallery.cmd to unlock your album."
          : "Couldn’t load this. Please try again."),
    );
  }
  return response;
}
