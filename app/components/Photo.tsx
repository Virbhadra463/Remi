import Image from "next/image";
import { useEffect, useState, useRef } from "react";
import { RefreshCcw } from "lucide-react";
import { api, type Match } from "../service";

export function Photo({
  id,
  large = false,
  alt,
  box,
  onReady,
}: {
  id: string;
  large?: boolean;
  alt: string;
  box?: Match["box"];
  onReady?: () => void;
}) {
  const [size, measure] = useState<[number, number]>();
  const node = useRef<HTMLSpanElement>(null);
  const [src, setSrc] = useState("");
  const [failed, fail] = useState(false);
  const [attempt, retry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    let url = "";
    async function load() {
      try {
        const res = await api("photos/" + id + (large ? "?large=true" : ""), {
          signal: controller.signal,
        });
        const blob = await res.blob();
        if (controller.signal.aborted) return;
        url = URL.createObjectURL(blob);
        setSrc(url);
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
      { rootMargin: "80px" },
    );
    observer.observe(node.current!);
    return () => {
      controller.abort();
      observer.disconnect();
      if (url) URL.revokeObjectURL(url);
    };
  }, [id, large, attempt]);
  return (
    <span className="photo" ref={node}>
      {failed ? (
        <button
          onClick={() => {
            fail(false);
            retry((x) => x + 1);
          }}
        >
          <RefreshCcw size={18} />
          Retry preview
        </button>
      ) : src ? (
        <Image
          src={src}
          fill
          unoptimized
          alt={alt}
          onLoad={(e) => {
            measure([
              e.currentTarget.naturalWidth,
              e.currentTarget.naturalHeight,
            ]);
            onReady?.();
          }}
          onError={() => fail(true)}
        />
      ) : (
        <span className="loading" role="status">
          Loading…
        </span>
      )}
      {size && box && (
        <svg
          className="faceMark"
          viewBox={`0 0 ${size[0]} ${size[1]}`}
          preserveAspectRatio="xMidYMid meet"
          aria-label="Highlighted face"
          role="img"
        >
          {["shadow", "frame"].map((name) => (
            <rect
              key={name}
              className={name}
              x={box[0] * size[0]}
              y={box[1] * size[1]}
              width={(box[2] - box[0]) * size[0]}
              height={(box[3] - box[1]) * size[1]}
              rx="5"
              vectorEffect="non-scaling-stroke"
            />
          ))}
        </svg>
      )}
    </span>
  );
}
