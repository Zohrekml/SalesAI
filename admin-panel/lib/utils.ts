import { clsx, type ClassValue } from "clsx"
import { twMerge } from "tailwind-merge"

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs))
}

/** FastAPI returns `detail` either as a string or as a list of validation-error objects;
 * rendering the list directly in a toast/JSX crashes React, so normalize to plain text. */
export function errorText(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          return String((item as { msg: unknown }).msg);
        }
        return "";
      })
      .map((message) => message.replace(/^Value error,\s*/, ""))
      .filter(Boolean);
    if (messages.length > 0) return messages.join("؛ ");
  }
  return fallback;
}
