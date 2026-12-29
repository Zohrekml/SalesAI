export type Subscription = {
  id: number;
  shop_id: number;
  plan_key: string;
  plan_name: string;
  months: number;
  starts_at: string;
  ends_at: string;
  monthly_turns: number;
  daily_turns: number;
  turns_per_minute: number;
  max_products: number;
  max_faqs: number;
  max_broadcasts_per_month: number;
  price_toman: number;
  status: string;
  note: string;
  created_at: string;
};

export type PlatformShop = {
  id: number;
  slug: string;
  name: string;
  owner_email: string | null;
  legacy_plan: string;
  effective_plan: string;
  effective_plan_label: string;
  subscription: Subscription | null;
  month_turns: number;
  month_cost_toman: number;
  products_count: number;
  faqs_count: number;
  created_at: string;
};

export type PlatformSummary = {
  total_shops: number;
  active_subscriptions: number;
  new_leads: number;
  month_turns: number;
  month_cost_toman: number;
  total_products: number;
};

export type PlatformPlan = {
  key: string;
  name: string;
  description: string;
  monthly_price_toman: number;
  discount_percent_3: number;
  discount_percent_12: number;
  monthly_turns: number;
  daily_turns: number;
  turns_per_minute: number;
  max_products: number;
  max_faqs: number;
  max_broadcasts_per_month: number;
  is_active: boolean;
  sort_order: number;
  price_1: number;
  price_3: number;
  price_12: number;
  active_subscriptions: number;
};

export type LeadStatus = "new" | "contacted" | "meeting" | "paid" | "rejected";

export type PlatformLead = {
  id: number;
  full_name: string;
  mobile: string;
  shop_name: string;
  shop_url: string | null;
  plan_key: string;
  months: number;
  quoted_price_toman: number;
  message: string;
  status: string;
  admin_note: string;
  created_at: string;
};

export const LEAD_STATUSES: LeadStatus[] = [
  "new",
  "contacted",
  "meeting",
  "paid",
  "rejected",
];

export const LEAD_STATUS_LABELS: Record<string, string> = {
  new: "جدید",
  contacted: "تماس گرفته شد",
  meeting: "جلسه",
  paid: "پرداخت کرد",
  rejected: "رد شد",
};

export function leadStatusClass(status: string): string {
  switch (status) {
    case "new":
      return "bg-blue-100 text-blue-800 border-blue-200";
    case "contacted":
      return "bg-amber-100 text-amber-800 border-amber-200";
    case "meeting":
      return "bg-purple-100 text-purple-800 border-purple-200";
    case "paid":
      return "bg-emerald-100 text-emerald-800 border-emerald-200";
    case "rejected":
      return "bg-rose-100 text-rose-800 border-rose-200";
    default:
      return "bg-muted text-muted-foreground";
  }
}

export function fa(value: number | string): string {
  const n = typeof value === "string" ? Number(value) : value;
  if (!Number.isFinite(n)) return "۰";
  return n.toLocaleString("fa-IR");
}

export function toman(value: number): string {
  return `${fa(Math.round(value))} تومان`;
}

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleDateString("fa-IR", { timeZone: "UTC" });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return "—";
  const d = new Date(iso.endsWith("Z") || iso.includes("+") ? iso : `${iso}Z`);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("fa-IR", {
    timeZone: "UTC",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
  });
}

export function extractErrorMessage(data: unknown, fallback: string): string {
  const detail = (data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) {
    return String(detail[0].msg).replace(/^Value error,\s*/, "");
  }
  return fallback;
}

/** Calls the platform proxy with the admin's httpOnly cookie attached by the Next server. */
export async function platformFetch(path: string, init: RequestInit = {}): Promise<Response> {
  const headers = new Headers(init.headers);
  if (init.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const res = await fetch(`/api/platform-proxy${path}`, {
    ...init,
    headers,
    cache: "no-store",
  });
  if (res.status === 401 && typeof window !== "undefined") {
    window.location.href = "/platform/login";
  }
  return res;
}

export async function responseError(res: Response, fallback: string): Promise<string> {
  const data = await res.json().catch(() => null);
  return extractErrorMessage(data, fallback);
}
