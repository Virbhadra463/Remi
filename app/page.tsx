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
  return (
    <main className="min-h-screen grid place-content-center gap-6 p-8">
      <p className="uppercase tracking-widest font-bold text-blueprint">Local setup · 00</p>
      <h1 className="font-serif text-5xl sm:text-7xl">Trip Photo Finder</h1>
      <p role="status" className="border-l-4 border-mustard pl-4">
        {ready ? "API connected" : "API unavailable"}
      </p>
    </main>
  );
}
