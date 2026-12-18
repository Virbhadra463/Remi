import { useEffect, useMemo, useRef, useState } from "react";
import {
  Check,
  Clock3,
  SkipForward,
  Undo2,
  X,
  ScanFace,
  ChevronRight,
} from "lucide-react";
import { api, type Match } from "../service";
import { Photo, ReviewImage } from "./Photo";
import { LOOKAHEAD, useReviewPreview } from "../reviewPreviews";
import { Original, Pick } from "./Downloads";
import { Button } from "./Button";

type Answer = "yes" | "no" | "skip" | "undo";
type Props = {
  scope: (items: Match[]) => Match[];
  hits: Match[];
  update: (data: Match[]) => void;
  checks: number;
  onCheck: () => void;
};
const MAX_CHECKS = 10;
function canGuide(hits: Match[], checks: number) {
  return (
    checks < MAX_CHECKS &&
    hits.filter((h) => h.kind === "confirmed" && h.box).length < 3
  );
}
const groups = [
  {
    kind: "confirmed",
    title: "Confirmed",
    note: "Yes marks your picks. Open any Auto photo to correct it.",
  },
  {
    kind: "match",
    title: "Likely matches",
    note: "Open a photo to check the highlighted face.",
  },
  {
    kind: "outfit",
    title: "Possible outfit matches",
    note: "Similar clothing, no matching face. Check the person in the yellow frame. Anyone wearing similar clothes could appear here.",
  },
  {
    kind: "possible",
    title: "Worth a look",
    note: "Weaker face matches. Check carefully, especially if your face was partly covered.",
  },
  {
    kind: "nearby",
    title: "Taken nearby in time",
    note: "Within 90 seconds of a confirmed shot. Check the whole photo for a covered or missed face.",
  },
] as const;

function ReviewDialog({
  progress,
  hit,
  order,
  close,
  answer,
  busy,
  error,
}: {
  progress: string;
  hit: Match;
  order: string[];
  close: () => void;
  answer: (vote: Answer) => void;
  busy: boolean;
  error: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const { image, retry } = useReviewPreview(order);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  const confirmed = hit.kind === "confirmed";
  const ready = Boolean(image);
  return (
    <dialog
      ref={ref}
      className="reviewDialog"
      aria-labelledby="question"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <button
        className="close"
        aria-label="Close review"
        disabled={busy}
        onClick={close}
      >
        <X />
      </button>
      <Original key={"save-" + hit.photo_key} id={hit.photo_key} />
      <ReviewImage key={hit.photo_key} hit={hit} image={image} retry={retry} />
      <section className="answerPanel">
        <div aria-live="polite">
          <h2 id="question">
            {confirmed
              ? "Confirmed"
              : hit.box
                ? "Is this you?"
                : "Are you in this photo?"}
          </h2>
          <p>
            {confirmed
              ? "You marked this photo Yes."
              : hit.box
                ? hit.kind === "outfit"
                  ? "Check the highlighted outfit. Clothing alone can be misleading."
                  : progress || "Check the face in the yellow frame."
                : `Taken ${hit.delta} seconds from a confirmed photo. No face match.`}
          </p>
          {error && <p role="alert">{error}</p>}
        </div>
        {confirmed ? (
          <Button onClick={close}>Done</Button>
        ) : (
          <div className="answers">
            <Button disabled={busy || !ready} onClick={() => answer("yes")}>
              <Check />
              Yes
            </Button>
            <Button
              variant="outline"
              disabled={busy || !ready}
              onClick={() => answer("no")}
            >
              <X />
              No
            </Button>
            <Button
              variant="plain"
              disabled={busy}
              onClick={() => answer("skip")}
            >
              <SkipForward />
              Skip
            </Button>
          </div>
        )}
      </section>
    </dialog>
  );
}

export function ReviewBoard({ hits, update, checks, onCheck, scope }: Props) {
  const [selected, select] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [notice, say] = useState("");
  const [error, warn] = useState("");
  const [skipped, skip] = useState<string[]>([]);
  const [history, remember] = useState<string[]>([]);
  const [limit, expand] = useState(24);
  const hit = hits.find((h) => h.review_key === selected);
  const order = useMemo(() => {
    if (!hit) return [];
    const ids = new Set([hit.photo_key]);
    if (hit.kind !== "confirmed") {
      for (const m of hits) {
        if (m.kind === hit.kind && !skipped.includes(m.review_key))
          ids.add(m.photo_key);
        if (ids.size === LOOKAHEAD + 1) break;
      }
    }
    return [...ids];
  }, [hit, hits, skipped]);
  const waiting = hits.filter(
    (h) => h.kind === "match" && !skipped.includes(h.review_key),
  );
  const confirmed = hits.filter(
    (h) => h.kind === "confirmed" || h.kind === "auto",
  );
  const autoCount = confirmed.filter((h) => h.kind === "auto").length;
  const guiding = canGuide(hits, checks);
  const last = history.at(-1);
  function open(m: Match) {
    warn("");
    select(m.review_key);
  }
  async function act(answer: Answer | "nearby") {
    if (busy) return;
    const key = answer === "undo" ? last : hit?.review_key;
    if (answer !== "nearby" && !key) return;
    setBusy(true);
    warn("");
    say("");
    try {
      const res =
        answer === "nearby"
          ? await api("search/nearby", { method: "POST" })
          : await api("search/review", {
              method: "POST",
              headers: { "Content-Type": "application/json" },
              body: JSON.stringify({ answer, review_key: key }),
            });
      const result: Match[] = await res.json();
      update(result);
      const next = scope(result);
      if (answer === "nearby") {
        const count = next.filter((h) => h.kind === "nearby").length;
        say(
          count
            ? `${count} time suggestions below.`
            : "No additional photos with nearby capture times.",
        );
      } else if (answer === "undo") {
        remember((h) => h.slice(0, -1));
        say("Last answer undone.");
      } else if (key) {
        if (hit?.kind === "match") onCheck();
        if (answer === "skip") {
          skip((s) => [...s, key]);
          say("Skipped. Rankings are unchanged.");
        } else {
          remember((h) => [...h, key]);
          say(
            answer === "yes"
              ? "Confirmed. Matches updated."
              : "Removed this suggestion. Matches updated.",
          );
        }
        const nextHit = next.find(
          (m) =>
            m.review_key !== key &&
            m.kind === hit?.kind &&
            !skipped.includes(m.review_key),
        );
        select(
          hit?.kind === "match" && canGuide(next, checks + 1)
            ? nextHit?.review_key
            : undefined,
        );
      }
    } catch (e) {
      warn(
        e instanceof Error ? e.message : "Unable to save. Please try again.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <div className="reviewBar">
        <div>
          <strong>{confirmed.length} confirmed</strong>
          <span> · {autoCount} automatic</span>
        </div>
        {guiding && waiting.length > 0 && (
          <Button disabled={busy} onClick={() => open(waiting[0])}>
            <ScanFace size={20} />
            Review photos
          </Button>
        )}
        {confirmed.some((h) => h.kind === "confirmed" && h.box) && (
          <Button
            disabled={busy}
            variant="outline"
            onClick={() => act("nearby")}
          >
            <Clock3 size={18} />
            {busy && !hit ? "Checking…" : "Find nearby photos"}
          </Button>
        )}
        {last && (
          <button disabled={busy} onClick={() => act("undo")}>
            <Undo2 size={16} />
            Undo
          </button>
        )}
      </div>
      <p className="reviewNote" role="status">
        {notice ||
          (guiding && waiting.length
            ? "Say Yes to add similar photos automatically. Stop whenever you like."
            : "Quick review complete. You can still check individual photos.")}
      </p>
      {!hit && error && <p role="alert">{error}</p>}
      {!hits.length && (
        <p className="empty">
          No close matches. Try another selfie in even light.
        </p>
      )}
      {groups.map((group) => {
        const items =
          group.kind === "confirmed"
            ? confirmed
            : hits.filter((h) => h.kind === group.kind);
        if (!items.length) return null;
        return (
          <section key={group.kind} className="suggestions">
            <h3>
              {group.title} <span>{items.length}</span>
            </h3>
            <p>{group.note}</p>
            <div className="gridPhotos">
              {items.slice(0, limit).map((m, i) => (
                <article key={m.review_key}>
                  <Photo id={m.photo_key} alt={`${group.title} ${i + 1}`} />
                  <button
                    disabled={busy}
                    aria-label={`Open ${group.title} ${i + 1}`}
                    onClick={() => open(m)}
                  />
                  <Pick id={m.photo_key} label={`${group.title} ${i + 1}`} />
                  <span className="reviewTag">
                    {m.kind === "confirmed" ? (
                      <>
                        <Check size={15} />
                        Yes
                      </>
                    ) : m.kind === "auto" ? (
                      "Auto"
                    ) : skipped.includes(m.review_key) ? (
                      "Skipped"
                    ) : m.kind === "outfit" ? (
                      "Check outfit"
                    ) : m.kind === "nearby" ? (
                      `${m.delta}s apart`
                    ) : (
                      <>
                        Check face <ChevronRight size={14} />
                      </>
                    )}
                  </span>
                </article>
              ))}
            </div>
            {items.length > limit && (
              <Button className="more" onClick={() => expand((n) => n + 24)}>
                Show more
              </Button>
            )}
          </section>
        );
      })}
      {hit && (
        <ReviewDialog
          progress={
            hit.kind === "auto"
              ? "Added automatically. Is the highlighted face yours?"
              : hit.kind === "match" && guiding
                ? `Quick review ${checks + 1}/${MAX_CHECKS} · ${autoCount} added automatically`
                : ""
          }
          hit={hit}
          order={order}
          close={() => select(undefined)}
          busy={busy}
          answer={act}
          error={error}
        />
      )}
    </>
  );
}
