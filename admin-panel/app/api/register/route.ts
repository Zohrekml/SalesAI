import { NextResponse } from "next/server";
import { apiFetch } from "@/lib/api";
import { setSessionToken } from "@/lib/session";

export async function POST(request: Request) {
  const body = await request.json();

  const res = await apiFetch("/api/auth/register", undefined, {
    method: "POST",
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const error = await res.json().catch(() => ({ detail: "خطا در ثبت‌نام" }));
    return NextResponse.json(error, { status: res.status });
  }

  const data = await res.json();
  await setSessionToken(data.access_token);
  return NextResponse.json({ ok: true });
}
