"use client";

import {
  useEffect,
  useRef,
  useSyncExternalStore,
  type Dispatch,
  type SetStateAction,
} from "react";
import { ArrowRight } from "lucide-react";
import { Button } from "./Button";

const preference = "remi.continuousScroll";
let enabled = false;

function continuous() {
  try {
    return enabled || localStorage.getItem(preference) === "yes";
  } catch {
    return enabled;
  }
}

function subscribe(refresh: () => void) {
  window.addEventListener(preference, refresh);
  window.addEventListener("storage", refresh);
  return () => {
    window.removeEventListener(preference, refresh);
    window.removeEventListener("storage", refresh);
  };
}

export function ShowMore({
  limit,
  expand,
}: {
  limit: number;
  expand: Dispatch<SetStateAction<number>>;
}) {
  const automatic = useSyncExternalStore(subscribe, continuous, () => false);
  const end = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!automatic || !end.current) return;
    const observer = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) return;
        observer.disconnect();
        expand((current) => (current === limit ? current + 48 : current));
      },
      { rootMargin: "800px 0px" },
    );
    observer.observe(end.current);
    return () => observer.disconnect();
  }, [automatic, limit, expand]);

  if (automatic) return <div ref={end} aria-hidden="true" />;
  function start() {
    enabled = true;
    try {
      localStorage.setItem(preference, "yes");
    } catch {
      // Keep scrolling for this visit if browser storage is disabled.
    }
    window.dispatchEvent(new Event(preference));
    expand((current) => current + 48);
  }

  return (
    <Button className="more" onClick={start}>
      Show more <ArrowRight size={17} />
    </Button>
  );
}
