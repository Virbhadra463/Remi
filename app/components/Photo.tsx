import Image from "next/image";
import { useEffect, useState, useRef } from "react";
import { RefreshCcw } from "lucide-react";
import type { Match } from "../service";
import { getCachedPhotoUrl, loadPhotoUrl } from "../thumbnails";

export function Photo({
  id,
  large = false,
  alt,
  interim = false,
}: {
  id: string;
  large?: boolean;
  alt: string;
  interim?: boolean;
}) {
  const node = useRef<HTMLSpanElement>(null);
  const cached = !large ? getCachedPhotoUrl(id) : undefined;
  const [src, setSrc] = useState("");
  const displaySrc = interim ? cached || "" : src || cached || "";
  const [failed, fail] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    if (interim || cached) return;
    const controller = new AbortController();
    let unmanagedUrl = "";
    async function load() {
      try {
        const result = await loadPhotoUrl(id, large, controller.signal);
        if (controller.signal.aborted) {
          if (!result.managed) URL.revokeObjectURL(result.url);
          return;
        }
        if (!result.managed) unmanagedUrl = result.url;
        setSrc(result.url);
      } catch {
        if (!controller.signal.aborted) fail(true);
      }
    }
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (entry.isIntersecting) {
          observer.disconnect();
          void load();
        }
      },
      { rootMargin: "320px 0px" },
    );
    observer.observe(node.current!);
    return () => {
      controller.abort();
      observer.disconnect();
      if (unmanagedUrl) URL.revokeObjectURL(unmanagedUrl);
    };
  }, [id, large, attempt, interim, cached]);
  return (
    <span className="photo" ref={node}>
      {failed && interim ? null : failed ? (
        <button
          onClick={() => {
            fail(false);
            retry((x) => x + 1);
          }}
        >
          <RefreshCcw size={18} />
          Retry preview
        </button>
      ) : displaySrc ? (
        <Image
          src={displaySrc}
          fill
          unoptimized
          alt={alt}
          loading={interim ? "eager" : "lazy"}
          onError={() => fail(true)}
        />
      ) : interim ? null : (
        <span className="loading" role="status">
          Loading…
        </span>
      )}
    </span>
  );
}

export function ReviewImage({
  image,
  hit,
  retry,
}: {
  image: HTMLImageElement | null | undefined;
  hit: Match;
  retry: () => void;
}) {
  if (image === undefined)
    return (
      <Photo id={hit.photo_key} alt="Preparing photo for review" interim />
    );
  if (image === null)
    return (
      <span className="photo">
        <button onClick={retry}>
          <RefreshCcw size={18} /> Retry preview
        </button>
      </span>
    );
  const { box } = hit;
  return (
    <span className="photo">
      <Image
        src={image.src}
        fill
        unoptimized
        loading="eager"
        alt="Trip photo for review"
      />
      {box && (
        <svg
          className="faceMark"
          viewBox={`0 0 ${image.naturalWidth} ${image.naturalHeight}`}
          preserveAspectRatio="xMidYMid meet"
          aria-label="Highlighted face"
          role="img"
        >
          {["shadow", "frame"].map((name) => (
            <rect
              key={name}
              className={name}
              x={box[0] * image.naturalWidth}
              y={box[1] * image.naturalHeight}
              width={(box[2] - box[0]) * image.naturalWidth}
              height={(box[3] - box[1]) * image.naturalHeight}
              rx="5"
              vectorEffect="non-scaling-stroke"
            />
          ))}
        </svg>
      )}
    </span>
  );
}
