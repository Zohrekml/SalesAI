import { NextRequest, NextResponse } from "next/server";
import { apiFetch } from "@/lib/api";
import { getSessionToken } from "@/lib/session";

async function handler(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  const token = await getSessionToken();
  if (!token) {
    return NextResponse.json({ detail: "وارد نشده‌اید" }, { status: 401 });
  }

  const body = ["GET", "HEAD"].includes(request.method)
    ? undefined
    : await request.arrayBuffer();
  const contentType = request.headers.get("content-type");

  const res = await apiFetch(`/api/${path.join("/")}${request.nextUrl.search}`, token, {
    method: request.method,
    body,
    headers: contentType ? { "Content-Type": contentType } : undefined,
  });

  if (res.status === 204 || res.status === 205 || res.status === 304) {
    return new NextResponse(null, { status: res.status });
  }

  // SSE / streaming responses must pass through chunk-by-chunk; buffering them would defeat
  // token streaming in the playground (or any future streaming endpoint).
  const responseContentType = res.headers.get("Content-Type") ?? "";
  if (responseContentType.includes("text/event-stream") && res.body) {
    return new NextResponse(res.body, {
      status: res.status,
      headers: {
        "Content-Type": "text/event-stream; charset=utf-8",
        "Cache-Control": "no-cache, no-transform",
        "X-Accel-Buffering": "no",
      },
    });
  }

  const buffer = await res.arrayBuffer();
  const headers: Record<string, string> = {
    "Content-Type": res.headers.get("Content-Type") ?? "application/json",
  };
  const disposition = res.headers.get("Content-Disposition");
  if (disposition) headers["Content-Disposition"] = disposition;

  return new NextResponse(buffer, { status: res.status, headers });
}

export {
  handler as GET,
  handler as POST,
  handler as PUT,
  handler as PATCH,
  handler as DELETE,
};
