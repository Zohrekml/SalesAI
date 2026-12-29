import { NextResponse } from "next/server";
import { apiFetch } from "@/lib/api";

// Public endpoint used by the pricing page's "request a plan" form. The browser never talks to
// the backend directly; this route forwards to the unauthenticated /api/public/leads endpoint.
export async function POST(request: Request) {
  const body = await request.text();

  const res = await apiFetch("/api/public/leads", undefined, {
    method: "POST",
    body,
    headers: { "Content-Type": "application/json" },
  });

  const data = await res.json().catch(() => ({ detail: "ثبت درخواست ناموفق بود" }));
  return NextResponse.json(data, { status: res.status });
}
