import { NextRequest } from "next/server";

async function relay(
  req: NextRequest,
  ctx: { params: Promise<{ path: string[] }> },
) {
  const route = (await ctx.params).path.join("/");
  const origin = process.env.API_ORIGIN || "http://127.0.0.1:8000";
  if (
    process.env.VERCEL ||
    process.env.REMI_API ||
    !/^http:\/\/127\.0\.0\.1:\d+$/.test(origin) ||
    !/^(download|photos\/details|videos\/download|search(?:\/(?:review|nearby|outfits))?|(?:photos|videos)(?:\/[a-f0-9]{64})?)$/.test(
      route,
    ) ||
    (route.startsWith("photos") && req.method !== "GET") ||
    (route.startsWith("videos") &&
      route !== "videos/download" &&
      req.method !== "GET") ||
    ((route.endsWith("download") || route.startsWith("search/")) &&
      req.method !== "POST")
  )
    return new Response(null, { status: 404 });
  const headers = new Headers();
  for (const name of [
    "authorization",
    "x-face-consent",
    "x-outfit-consent",
    "content-type",
  ]) {
    const val = req.headers.get(name);
    if (val) headers.set(name, val);
  }
  if (!headers.has("authorization")) return new Response(null, { status: 401 });
  if (Number(req.headers.get("content-length")) > 12582912)
    return Response.json({ detail: "selfie_too_large" }, { status: 413 });
  const suffix =
    req.nextUrl.searchParams.get("prefetch") === "true"
      ? "?prefetch=true"
      : req.nextUrl.searchParams.get("large") === "true"
        ? "?large=true"
        : "";
  try {
    const options: RequestInit & { duplex: "half" } = {
      method: req.method,
      headers,
      body: req.body,
      duplex: "half",
      cache: "no-store",
      redirect: "error",
      signal: route.endsWith("download")
        ? req.signal
        : AbortSignal.any([req.signal, AbortSignal.timeout(90000)]),
    };
    const res = await fetch(origin + "/api/" + route + suffix, options);
    return new Response(res.body, {
      status: res.status,
      headers: {
        ...(route.endsWith("download") && res.ok
          ? {
              "Content-Disposition":
                res.headers.get("content-disposition") || "attachment",
            }
          : {}),
        "Content-Type": res.headers.get("content-type") || "application/json",
        "Cache-Control": "private, no-store",
        "X-Content-Type-Options": "nosniff",
      },
    });
  } catch {
    return Response.json({ detail: "offline" }, { status: 503 });
  }
}
export { relay as GET, relay as POST, relay as DELETE };
