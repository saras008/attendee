import { NextResponse } from "next/server";

import type { UpstreamResult } from "@/lib/api/upstream";

export function apiError(message: string, status: number): NextResponse {
  return NextResponse.json({ error: message }, { status });
}

export function upstreamResponse(result: UpstreamResult): NextResponse {
  const headers = new Headers();
  if (result.contentType) headers.set("Content-Type", result.contentType);
  if (result.contentDisposition) headers.set("Content-Disposition", result.contentDisposition);
  headers.set("Cache-Control", "no-store");
  if (result.status === 204) {
    return new NextResponse(null, { status: 204, headers });
  }
  return new NextResponse(result.body, { status: result.status, headers });
}

export function errorMessage(error: unknown): string {
  if (error instanceof Error) return error.message;
  return "Unexpected error";
}
