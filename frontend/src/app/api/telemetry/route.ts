import { NextResponse } from "next/server";

const OTLP_ENDPOINT = (process.env.OTEL_EXPORTER_OTLP_ENDPOINT || "").trim();

export async function POST(request: Request): Promise<NextResponse> {
  if (!OTLP_ENDPOINT) {
    return NextResponse.json({ accepted: false, reason: "otlp_not_configured" }, { status: 202 });
  }

  try {
    const payload = await request.text();
    const upstream = await fetch(OTLP_ENDPOINT, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: payload,
      signal: AbortSignal.timeout(2500),
    });
    return NextResponse.json({ accepted: upstream.ok }, { status: upstream.ok ? 200 : 202 });
  } catch {
    return NextResponse.json({ accepted: false }, { status: 202 });
  }
}
