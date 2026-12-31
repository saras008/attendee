import { backendUrl } from "@/lib/config";

export const dynamic = "force-dynamic";

export async function GET() {
  let ready = false;
  try {
    const upstream = await fetch(backendUrl("/health/lb"), {
      cache: "no-store",
      redirect: "error",
      signal: AbortSignal.timeout(3500),
    });
    ready = upstream.status === 200 && (await upstream.json())?.status === "ready";
  } catch {
    // Keep the probe independent of cookies and never expose upstream errors.
  }
  return Response.json(
    { status: ready ? "ready" : "unavailable" },
    { status: ready ? 200 : 503, headers: { "Cache-Control": "no-store" } },
  );
}
