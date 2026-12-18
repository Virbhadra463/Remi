import { NextRequest, NextResponse } from "next/server";

const name = "__Host-remi-device";
const token = /^[A-Za-z0-9_-]{43}$/;
function reply(status: number, access?: string, device?: string) {
  const headers = { "Cache-Control": "private, no-store" };
  const res = access
    ? NextResponse.json({ token: access }, { status, headers })
    : new NextResponse(null, { status, headers });
  if (device !== undefined)
    res.cookies.set(name, device, {
      secure: true,
      httpOnly: true,
      sameSite: "lax",
      path: "/",
      maxAge: device ? 30 * 86400 : 0,
    });
  return res;
}

// The browser only receives a short-lived access token in JSON.
// The long-lived credential stays inside a first-party HttpOnly cookie.
export async function POST(req: NextRequest) {
  const origin = process.env.REMI_API || "";
  if (!/^https:\/\/[a-z0-9-]+\.onrender\.com$/.test(origin)) return reply(404);
  if (
    req.headers.get("origin") !==
      (process.env.VERCEL ? "https:" : req.nextUrl.protocol) +
        "//" +
        req.headers.get("host") ||
    req.headers.get("content-type") !== "application/json"
  )
    return reply(403);
  const body = await req.json().catch(() => null);
  if (!body || !["login", "restore", "logout"].includes(body.action))
    return reply(400);
  const login = body.action === "login";
  const logout = body.action === "logout";
  const device = req.cookies.get(name)?.value;
  if (
    login &&
    (typeof body.credential !== "string" ||
      body.credential.length > 8192 ||
      typeof body.nonce !== "string" ||
      !token.test(body.nonce))
  )
    return reply(400);
  if (!login && (!device || !token.test(device)))
    return reply(204, undefined, device ? "" : undefined);
  const url = origin + "/api/session";
  try {
    const res = await fetch(login ? url : url + "/restore", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      cache: "no-store",
      redirect: "error",
      body: JSON.stringify(
        login
          ? { nonce: body.nonce, credential: body.credential, remember: true }
          : { device },
      ),
    });
    if (!login && (res.status === 401 || res.status === 403))
      return reply(204, undefined, "");
    if (!res.ok) return reply(res.status);
    const data = await res.json();
    if (typeof data.token !== "string" || !token.test(data.token))
      return reply(502);
    if (login && (typeof data.device !== "string" || !token.test(data.device)))
      return reply(502);
    if (logout) {
      const ended = await fetch(url, {
        method: "DELETE",
        cache: "no-store",
        redirect: "error",
        headers: { Authorization: "Bearer " + data.token },
      });
      if (!ended.ok) return reply(503);
      return reply(204, undefined, "");
    }
    return reply(200, data.token, login ? data.device : undefined);
  } catch {
    return reply(503);
  }
}
