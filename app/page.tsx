import { Album } from "./components/Album";
import { connection } from "next/server";

async function isReady(): Promise<boolean> {
  try {
    const origin = process.env.API_ORIGIN ?? "http://127.0.0.1:8000";
    const response = await fetch(`${origin}/health`, {
      cache: "no-store",
      signal: AbortSignal.timeout(2000),
    });
    return response.ok && (await response.json()).status === "ok";
  } catch {
    return false;
  }
}

export default async function Home() {
  await connection();
  const ready = await isReady();
  return <Album ready={ready} />;
}
