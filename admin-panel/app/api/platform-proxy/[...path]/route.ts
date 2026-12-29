import { NextRequest, NextResponse } from "next/server";
import { apiFetch } from "@/lib/api";
import { getPlatformToken } from "@/lib/session";

async function handler(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> }
) {
  const { path } = await context.params;
  const token = await getPlatformToken();
  if (!token) {
    return NextResponse.json({ detail: "وارد نشده‌اید" }, { status: 401 });
  }

  const body = ["GET", "HEAD"].includes(request.method)
    ? undefined
    : await request.arrayBuffer();
  const contentType = request.headers.get("content-type");

  const res = await apiFetch(`/api/platform/${path.join("/")}${request.nextUrl.search}`, token, {
    method: request.method,
    body,
    headers: contentType ? { "Content-Type": contentType } : undefined,
  });

  if (res.status === 204 || res.status === 205 || res.status === 304) {
    return new NextResponse(null, { status: res.status });
  }

  const buffer = await res.arrayBuffer();
  return new NextResponse(buffer, {
    status: res.status,
    headers: {
      "Content-Type": res.headers.get("Content-Type") ?? "application/json",
    },
  });
}

export {
  handler as GET,
  handler as POST,
  handler as PUT,
  handler as PATCH,
  handler as DELETE,
};
