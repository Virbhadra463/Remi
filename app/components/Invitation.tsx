"use client";
import { useEffect, useRef, useState } from "react";
import { signIn } from "../service";
import { clearUserThumbCache, initR2Thumbs } from "../thumbnails";
import { Album } from "./Album";
import { Landscape } from "./Landscape";

declare global {
  interface Window {
    google: { accounts: { id: Identity } };
  }
}
type Identity = {
  initialize(options: {
    client_id: string;
    nonce: string;
    callback: (data: { credential: string }) => void;
  }): void;
  renderButton(
    element: HTMLElement,
    options: { theme: string; size: string },
  ): void;
};

export function Invitation({ origin }: { origin: string }) {
  const button = useRef<HTMLDivElement>(null);
  const [trusted, setTrusted] = useState(false);
  const [ready, unlock] = useState(false);
  const [renderReady, setRenderReady] = useState(false);
  const [message, say] = useState(
    origin
      ? "Opening your private album… The server may take a minute to wake up."
      : "Your organizer is setting up this private album.",
  );
  const [retry, failed] = useState(false);
  useEffect(() => {
    if (!origin) return;
    const controller = new AbortController();
    const script = document.createElement("script");
    function fail(message: string) {
      if (controller.signal.aborted) return;
      say(message);
      failed(true);
      button.current?.replaceChildren();
    }
    async function start() {
      const thumbRes = await fetch("/api/thumb-token", {
        cache: "no-store",
        redirect: "error",
        signal: controller.signal,
      }).catch(() => null);
      if (controller.signal.aborted) return;
      if (thumbRes && thumbRes.status === 200) {
        const data = (await thumbRes.json()) as {
          token: string;
          userId: string;
          origin: string;
        };
        initR2Thumbs({
          token: data.token,
          userId: data.userId,
          origin: data.origin,
          onExpired: () => {
            unlock(false);
            setRenderReady(false);
          },
        });
        setTrusted(true);
        unlock(true);
        fetch(origin + "/health", {
          mode: "cors",
          cache: "no-store",
          signal: controller.signal,
        }).catch(() => {});
        const restoreRender = (attempt: number) => {
          fetch("/device-session", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ action: "restore" }),
            signal: controller.signal,
            redirect: "error",
          })
            .then(async (saved) => {
              if (controller.signal.aborted) return;
              if (saved.status === 200) {
                const { token } = await saved.json();
                if (/^[a-zA-Z0-9_-]{43}$/.test(token)) {
                  signIn(origin, token);
                  setRenderReady(true);
                }
                return;
              }
              if (saved.status >= 500 && attempt < 2) {
                window.setTimeout(() => restoreRender(attempt + 1), 5000);
              }
            })
            .catch(() => {
              if (!controller.signal.aborted && attempt < 2) {
                window.setTimeout(() => restoreRender(attempt + 1), 5000);
              }
            });
        };
        restoreRender(0);
        return;
      }
      if (thumbRes && thumbRes.status === 401) {
        await clearUserThumbCache();
      }

      const saved = await fetch("/device-session", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ action: "restore" }),
        signal: controller.signal,
        redirect: "error",
      });
      if (controller.signal.aborted) return;
      if (saved.status === 200) {
        const { token } = await saved.json();
        if (!/^[a-zA-Z0-9_-]{43}$/.test(token)) throw Error();
        signIn(origin, token);
        setTrusted(true);
        setRenderReady(true);
        unlock(true);
        return;
      }
      if (saved.status !== 204 && saved.status !== 404) throw Error();
      const res = await fetch(origin + "/api/challenge", {
        method: "POST",
        redirect: "error",
        signal: controller.signal,
      });
      if (!res.ok) throw Error();
      const { client, nonce, registration } = await res.json();
      if (controller.signal.aborted) return;
      script.src = "https://accounts.google.com/gsi/client";
      script.onerror = () => fail("Google sign-in couldn’t load.");
      script.onload = () => {
        if (!button.current || controller.signal.aborted) return;
        const identity = window.google.accounts.id;
        identity.initialize({
          client_id: client,
          nonce,
          callback: async ({ credential }) => {
            try {
              const persist = saved.status === 204;
              const login = await fetch(
                persist ? "/device-session" : origin + "/api/session",
                {
                  method: "POST",
                  headers: { "Content-Type": "application/json" },
                  body: JSON.stringify(
                    persist
                      ? { action: "login", nonce, credential }
                      : { nonce, credential },
                  ),
                  redirect: "error",
                  signal: controller.signal,
                },
              );
              if (login.status === 403)
                return fail(
                  registration === "open"
                    ? "Try again with a verified Google account."
                    : "This Google account isn’t on the trip list. Try your invited account.",
                );
              if (!login.ok) throw Error();
              const { token } = await login.json();
              if (!/^[a-zA-Z0-9_-]{43}$/.test(token)) throw Error();
              const thumbAuth = await fetch("/api/thumb-token", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ credential }),
                cache: "no-store",
                redirect: "error",
                signal: controller.signal,
              }).catch(() => null);
              if (thumbAuth && thumbAuth.ok) {
                const td = (await thumbAuth.json()) as {
                  token: string;
                  userId: string;
                  origin: string;
                };
                initR2Thumbs({
                  token: td.token,
                  userId: td.userId,
                  origin: td.origin,
                  onExpired: () => {
                    unlock(false);
                    setRenderReady(false);
                  },
                });
              }
              signIn(origin, token);
              setTrusted(persist);
              setRenderReady(true);
              unlock(true);
            } catch {
              fail("Sign-in expired or unavailable. Please try again.");
            }
          },
        });
        say(
          registration === "open"
            ? "Sign in with Google to browse and download the trip photos."
            : "Use the Google account your trip organizer invited.",
        );
        setTrusted(saved.status === 204);
        identity.renderButton(button.current, {
          theme: "outline",
          size: "large",
        });
      };
      document.head.append(script);
    }
    start().catch(() => fail("This private album isn’t available yet."));
    return () => {
      controller.abort();
      script.remove();
    };
  }, [origin]);
  if (ready)
    return <Album ready hosted trusted={trusted} renderReady={renderReady} />;
  return (
    <main>
      <header className="mast">
        <span className="brand">
          remi<span>.</span>
        </span>
      </header>
      <section className="hero">
        <div className="story">
          <div className="eyebrow">
            <span />
            TRIP ALBUM
          </div>
          <h1>
            Find your
            <br />
            <em>memories.</em>
          </h1>
          <p role="status">{message}</p>
          <div ref={button} />
          {trusted && !retry && (
            <small className="trustedDevice">
              This browser stays signed in for 30 days. Sign out on shared
              devices.
            </small>
          )}
          {retry && (
            <button onClick={() => location.reload()}>Try again</button>
          )}
        </div>
        <Landscape />
      </section>
    </main>
  );
}
