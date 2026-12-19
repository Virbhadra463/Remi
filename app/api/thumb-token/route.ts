import { createCipheriv, createDecipheriv, createHash, createHmac } from "crypto";
import { NextRequest, NextResponse } from "next/server";

const COOKIE_NAME = "__Host-remi-device";
const DEVICE_TOKEN = /^[A-Za-z0-9_-]{43}$/;
const DAY = 86400;

function b64url(input: Buffer | string): string {
  return Buffer.from(input)
    .toString("base64")
    .replace(/\+/g, "-")
    .replace(/\//g, "_")
    .replace(/=+$/g, "");
}

function signHs256(sub: string, secret: string): string {
  const header = b64url(JSON.stringify({ alg: "HS256", typ: "JWT" }));
  const exp = Math.floor(Date.now() / 1000) + DAY;
  const payload = b64url(JSON.stringify({ sub, exp }));
  const sig = b64url(
    createHmac("sha256", secret).update(`${header}.${payload}`).digest(),
  );
  return `${header}.${payload}.${sig}`;
}

function invitedEmails(): Set<string> {
  const out = new Set<string>();
  for (const [key, value] of Object.entries(process.env)) {
    if (/^REMI_EMAILS(?:_[0-9]+)?$/.test(key) && value) {
      for (const addr of value.split(",")) {
        const clean = addr.trim().toLowerCase();
        if (clean) out.add(clean);
      }
    }
  }
  return out;
}

function isAllowed(email: string): boolean {
  if (process.env.REMI_OPEN_REGISTRATION === "true") return true;
  return invitedEmails().has(email.trim().toLowerCase());
}

function deviceNamespace(indexKeyB64: string, clientId: string): Buffer {
  const key = Buffer.from(indexKeyB64, "base64");
  return createHmac("sha256", key)
    .update(`remi/trusted/v1/${clientId}`)
    .digest();
}

async function queryTurso(
  url: string,
  authToken: string,
  sql: string,
  args: string[],
): Promise<string[] | null> {
  const endpoint = url.replace(/^libsql:\/\//, "https://").replace(/\/$/, "") + "/v2/pipeline";
  const res = await fetch(endpoint, {
    method: "POST",
    headers: {
      Authorization: `Bearer ${authToken}`,
      "Content-Type": "application/json",
    },
    body: JSON.stringify({
      requests: [
        {
          type: "execute",
          stmt: {
            sql,
            args: args.map((value) => ({ type: "text", value })),
          },
        },
        { type: "close" },
      ],
    }),
    cache: "no-store",
    redirect: "error",
  });
  if (!res.ok) return null;
  const data = (await res.json()) as {
    results?: Array<{
      type?: string;
      response?: { result?: { rows?: Array<Array<{ value?: string }>> } };
    }>;
  };
  const first = data.results?.[0];
  if (!first || first.type === "error") return null;
  const rows = first.response?.result?.rows || [];
  if (!rows.length) return [];
  return rows[0].map((cell) => String(cell?.value ?? ""));
}

async function validateDeviceCookie(
  secretCookie: string,
): Promise<{ userId: string } | null> {
  const tursoUrl = process.env.TURSO_DATABASE_URL || "";
  const tursoToken = process.env.TURSO_AUTH_TOKEN || "";
  const indexKey = process.env.REMI_INDEX_KEY || "";
  const clientId = process.env.GOOGLE_CLIENT_ID || "";
  if (!tursoUrl || !tursoToken || !indexKey || !clientId) return null;

  const device = createHash("sha256").update(secretCookie).digest("hex");
  const now = Math.floor(Date.now() / 1000);
  const rows = await queryTurso(
    tursoUrl,
    tursoToken,
    "SELECT payload FROM remi_devices WHERE device=? AND expires>?",
    [device, String(now)],
  );
  if (!rows || !rows.length) return null;

  try {
    const raw = Buffer.from(rows[0], "base64");
    if (raw.length < 28) return null;
    const ns = deviceNamespace(indexKey, clientId);
    const cipherKey = createHmac("sha256", ns).update("payload").digest();
    const nonce = raw.subarray(0, 12);
    const tag = raw.subarray(raw.length - 16);
    const ciphertext = raw.subarray(12, raw.length - 16);
    const decipher = createDecipheriv("aes-256-gcm", cipherKey, nonce);
    decipher.setAAD(Buffer.from(device, "utf8"));
    decipher.setAuthTag(tag);
    const plain = Buffer.concat([decipher.update(ciphertext), decipher.final()]);
    const [identity, expires] = JSON.parse(plain.toString("utf8")) as [
      unknown,
      unknown,
    ];
    if (
      typeof identity !== "string" ||
      typeof expires !== "number" ||
      expires <= now ||
      !isAllowed(identity)
    ) {
      return null;
    }
    const userId = createHmac("sha256", ns)
      .update(identity)
      .digest("hex")
      .slice(0, 24);
    return { userId };
  } catch {
    return null;
  }
}

async function validateGoogleCredential(
  credential: string,
): Promise<{ userId: string } | null> {
  const clientId = process.env.GOOGLE_CLIENT_ID || "";
  if (!clientId || !credential) return null;
  try {
    const res = await fetch(
      `https://oauth2.googleapis.com/tokeninfo?id_token=${encodeURIComponent(credential)}`,
      { cache: "no-store", redirect: "error" },
    );
    if (!res.ok) return null;
    const claims = (await res.json()) as {
      aud?: string;
      email?: string;
      email_verified?: string | boolean;
      exp?: string | number;
    };
    const exp = Number(claims.exp || 0);
    if (
      claims.aud !== clientId ||
      (claims.email_verified !== true && claims.email_verified !== "true") ||
      !claims.email ||
      exp <= Math.floor(Date.now() / 1000) ||
      !isAllowed(claims.email)
    ) {
      return null;
    }
    const seed = process.env.JWT_SECRET || clientId;
    const userId = createHmac("sha256", seed)
      .update(claims.email.toLowerCase())
      .digest("hex")
      .slice(0, 24);
    return { userId };
  } catch {
    return null;
  }
}

// Keep unused import check satisfied if tree-shaken
void createCipheriv;

function replyUnauthorized() {
  return NextResponse.json(
    { error: "unauthorized" },
    { status: 401, headers: { "Cache-Control": "private, no-store" } },
  );
}

async function handle(req: NextRequest, credential?: string) {
  const jwtSecret = process.env.JWT_SECRET || "";
  const thumbsOrigin = (process.env.NEXT_PUBLIC_THUMBS_ORIGIN || "").replace(
    /\/$/,
    "",
  );
  if (!jwtSecret || !thumbsOrigin) {
    return NextResponse.json(
      { error: "thumbs_not_configured" },
      { status: 404, headers: { "Cache-Control": "private, no-store" } },
    );
  }

  let auth: { userId: string } | null = null;
  const cookie = req.cookies.get(COOKIE_NAME)?.value;
  if (cookie && DEVICE_TOKEN.test(cookie)) {
    auth = await validateDeviceCookie(cookie);
  }
  if (!auth && credential) {
    auth = await validateGoogleCredential(credential);
  }
  if (!auth) return replyUnauthorized();

  const token = signHs256(auth.userId, jwtSecret);
  return NextResponse.json(
    { token, userId: auth.userId, origin: thumbsOrigin },
    { status: 200, headers: { "Cache-Control": "private, no-store" } },
  );
}

export async function GET(req: NextRequest) {
  return handle(req);
}

export async function POST(req: NextRequest) {
  const body = (await req.json().catch(() => null)) as {
    credential?: unknown;
  } | null;
  const credential =
    body && typeof body.credential === "string" ? body.credential : undefined;
  return handle(req, credential);
}
