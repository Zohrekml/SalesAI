import { NextResponse } from "next/server";
import { apiFetch } from "@/lib/api";
import { setPlatformToken } from "@/lib/session";

export async function POST(request: Request) {
  const body = await request.json();

  const res = await apiFetch("/api/platform/auth/login", undefined, {
    method: "POST",
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: "نام کاربری یا رمز عبور اشتباه است" }));
    return NextResponse.json(error, { status: res.status });
  }

  const data = await res.json();
  await setPlatformToken(data.access_token);
  return NextResponse.json({ ok: true });
}
