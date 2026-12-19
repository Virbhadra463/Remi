interface R2ObjectBody {
  body: ReadableStream;
  httpEtag: string;
}

interface R2Bucket {
  get(key: string): Promise<R2ObjectBody | null>;
}

interface Env {
  REMI_THUMBS: R2Bucket;
  JWT_SECRET: string;
  APP_ORIGIN: string;
}

const enc = new TextEncoder();

function b64urlToBytes(input: string): Uint8Array {
  const pad = "=".repeat((4 - (input.length % 4)) % 4);
  const b64 = (input + pad).replace(/-/g, "+").replace(/_/g, "/");
  const raw = atob(b64);
  const out = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) out[i] = raw.charCodeAt(i);
  return out;
}

async function verifyJwt(token: string, secret: string): Promise<boolean> {
  const parts = token.split(".");
  if (parts.length !== 3) return false;
  try {
    const key = await crypto.subtle.importKey(
      "raw",
      enc.encode(secret),
      { name: "HMAC", hash: "SHA-256" },
      false,
      ["verify"],
    );
    const ok = await crypto.subtle.verify(
      "HMAC",
      key,
      b64urlToBytes(parts[2]),
      enc.encode(`${parts[0]}.${parts[1]}`),
    );
    if (!ok) return false;
    const payload = JSON.parse(
      new TextDecoder().decode(b64urlToBytes(parts[1])),
    ) as { sub?: unknown; exp?: unknown };
    return (
      typeof payload.sub === "string" &&
      payload.sub.length > 0 &&
      typeof payload.exp === "number" &&
      payload.exp > Math.floor(Date.now() / 1000)
    );
  } catch {
    return false;
  }
}

function corsHeaders(origin: string): HeadersInit {
  return {
    "Access-Control-Allow-Origin": origin,
    "Access-Control-Allow-Methods": "GET, OPTIONS",
    Vary: "Origin",
  };
}

const worker = {
  async fetch(request: Request, env: Env): Promise<Response> {
    const cors = corsHeaders(env.APP_ORIGIN);
    if (request.method === "OPTIONS") {
      return new Response(null, { status: 204, headers: cors });
    }
    if (request.method !== "GET") {
      return new Response("Method not allowed", { status: 405, headers: cors });
    }
    const url = new URL(request.url);
    const token = url.searchParams.get("t") || "";
    if (!env.JWT_SECRET || !(await verifyJwt(token, env.JWT_SECRET))) {
      return new Response("Unauthorized", { status: 401, headers: cors });
    }

    if (url.pathname === "/manifest.json") {
      const obj = await env.REMI_THUMBS.get("manifest.json");
      if (!obj) return new Response("Not found", { status: 404, headers: cors });
      if (request.headers.get("If-None-Match") === obj.httpEtag) {
        return new Response(null, {
          status: 304,
          headers: { ...cors, ETag: obj.httpEtag },
        });
      }
      return new Response(obj.body, {
        status: 200,
        headers: {
          ...cors,
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": "private, max-age=60",
          ETag: obj.httpEtag,
        },
      });
    }

    if (/^\/t\/[A-Za-z0-9_-]+\.webp$/.test(url.pathname)) {
      const obj = await env.REMI_THUMBS.get(url.pathname.slice(1));
      if (!obj) return new Response("Not found", { status: 404, headers: cors });
      return new Response(obj.body, {
        status: 200,
        headers: {
          ...cors,
          "Content-Type": "image/webp",
          "Cache-Control": "private, max-age=31536000, immutable",
          ETag: obj.httpEtag,
        },
      });
    }

    return new Response("Not found", { status: 404, headers: cors });
  },
};

export default worker;
