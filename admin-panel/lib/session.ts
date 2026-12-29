import { cookies } from "next/headers";

const COOKIE_NAME = "session";
const MAX_AGE_SECONDS = 60 * 60 * 24 * 7;
const PLATFORM_COOKIE_NAME = "platform_session";
const PLATFORM_MAX_AGE_SECONDS = 60 * 60 * 12;

const baseCookieOptions = {
  httpOnly: true,
  secure: process.env.NODE_ENV === "production",
  sameSite: "lax" as const,
  path: "/",
};

export async function getSessionToken(): Promise<string | undefined> {
  const store = await cookies();
  return store.get(COOKIE_NAME)?.value;
}

export async function setSessionToken(token: string): Promise<void> {
  const store = await cookies();
  store.set(COOKIE_NAME, token, {
    ...baseCookieOptions,
    maxAge: MAX_AGE_SECONDS,
  });
}

export async function clearSessionToken(): Promise<void> {
  const store = await cookies();
  store.delete(COOKIE_NAME);
}

export async function getPlatformToken(): Promise<string | undefined> {
  const store = await cookies();
  return store.get(PLATFORM_COOKIE_NAME)?.value;
}

export async function setPlatformToken(token: string): Promise<void> {
  const store = await cookies();
  store.set(PLATFORM_COOKIE_NAME, token, {
    ...baseCookieOptions,
    maxAge: PLATFORM_MAX_AGE_SECONDS,
  });
}

export async function clearPlatformToken(): Promise<void> {
  const store = await cookies();
  store.delete(PLATFORM_COOKIE_NAME);
}
