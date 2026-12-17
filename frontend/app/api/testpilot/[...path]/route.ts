import type { NextRequest } from "next/server";

const allowedReads = /^(health|scenarios|evaluations(?:\/(live|replay)\/payment-[1-3])?|analyses\/[0-9a-f-]{36}(?:\/quality)?)$/i;
type Context = { params: Promise<{ path: string[] }> };

async function forward(request: NextRequest, context: Context) {
  const path = (await context.params).path.join("/");
  const post = request.method === "POST";
  if (post ? path !== "analyses" : !allowedReads.test(path)) {
    return Response.json({ detail: "Route unavailable." }, { status: 404 });
  }
  try {
    const origin = new URL(process.env.TESTPILOT_API_URL ?? "http://127.0.0.1:8000");
    const url = new URL("/api/v1/" + path, origin);
    const headers = new Headers();
    if (post) {
      headers.set("Content-Type", "application/json");
      const accessCode = request.headers.get("X-TestPilot-Access-Code");
      if (accessCode) headers.set("X-TestPilot-Access-Code", accessCode);
    }
    const response = await fetch(url, {
      method: request.method,
      headers,
      body: post ? await request.text() : undefined,
      cache: "no-store", redirect: "error",
      signal: AbortSignal.any([request.signal, AbortSignal.timeout(12000)]),
    });
    if (!response.ok) return Response.json({ detail: "TestPilot request failed." }, { status: response.status });
    return new Response(response.body, {
      status: response.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json({ detail: "FastAPI is unavailable." }, { status: 503 });
  }
}

export const GET = forward;
export const POST = forward;
