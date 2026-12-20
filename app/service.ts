export type Match = {
  photo_key: string;
  similarity: number;
  box: [number, number, number, number] | null;
  review_key: string;
  kind: "confirmed" | "auto" | "match" | "possible" | "nearby" | "outfit";
  delta: number | null;
  can_undo: boolean;
};
const messages: Record<string, string> = {
  original_unavailable:
    "Original unavailable. It may have changed or moved in Drive.",
  not_indexed: "The album changed. Refresh and select your photos again.",
  stale_review: "This review changed. Refresh the page and try again.",
  confirm_face_first:
    "Confirm a highlighted face before looking for nearby photos.",
  times_unavailable:
    "Could not read capture times. Check your connection and retry.",
  device_storage_unavailable:
    "Could not update your saved reference. Please try again.",
  no_face: "No face found. Try a brighter, front-facing photo.",
  multiple_faces: "Choose a selfie with just you in the frame.",
  unreadable_selfie: "That image couldn’t be opened. Try a JPEG or PNG.",
  selfie_too_large: "Choose an image under 12 MB.",
  unsupported_type: "Choose a JPEG, PNG, WebP or HEIC photo.",
  offline: "Remi is offline. Reopen Remi-Gallery.cmd.",
  index_missing: "Run the organizer to index a test batch first.",
};
let hosted: { origin: string; token: string } | undefined;
export function signIn(origin: string, token: string) {
  hosted = { origin, token };
}
export function access() {
  if (hosted) return hosted.token;
  const hash = location.hash.slice(1);
  if (/^[A-Za-z0-9_-]{43}$/.test(hash)) {
    sessionStorage.setItem("remi.session", hash);
    history.replaceState(null, "", location.pathname);
  }
  return sessionStorage.getItem("remi.session");
}
function isHostedSite() {
  return (
    hosted !== undefined ||
    (typeof window !== "undefined" &&
      !/^(127\.0\.0\.1|localhost)$/.test(window.location.hostname))
  );
}
export async function api(path: string, options: RequestInit = {}) {
  const token = access();
  if (!token)
    throw Error(
      isHostedSite()
        ? "The server is still waking up. Wait a few seconds and try again."
        : "Open Remi-Gallery.cmd on your PC to access this private album.",
    );
  const headers = new Headers(options.headers);
  headers.set("Authorization", "Bearer " + token);
  const response = await fetch(
    (hosted ? hosted.origin + "/api/" : "/api/remi/") + path,
    {
      ...options,
      redirect: "error",
      referrerPolicy: "no-referrer",
      headers,
      cache: "no-store",
    },
  );
  if (!response.ok) {
    if (hosted && response.status === 401) {
      location.reload();
      throw Error("Sign in again.");
    }
    const body = await response.json().catch(() => ({}));
    throw Error(
      messages[body.detail] ||
        ([401, 403].includes(response.status)
          ? isHostedSite()
            ? "Please sign in again to access this album."
            : "Reopen Remi-Gallery.cmd to unlock your album."
          : "Couldn’t load this. Please try again."),
    );
  }
  return response;
}
