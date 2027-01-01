import Link from "next/link";
import { redirect } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { getSessionToken } from "@/lib/session";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import { Eye, HelpCircle, MousePointerClick } from "lucide-react";

type Summary = {
  event_counts: Record<string, number>;
  products: { product_id: number; title: string; views: number; purchase_clicks: number }[];
  recent_conversations: {
    id: number;
    mode: string;
    channel: string;
    telegram_user_id: number | null;
    created_at: string;
    message_count: number;
  }[];
};

type Usage = {
  plan: string;
  plan_label: string;
  period_start: string;
  period_end: string;
  month: {
    turns: number;
    prompt_tokens: number;
    completion_tokens: number;
    total_tokens: number;
    cost_toman: number;
  };
  today_turns: number;
  remaining_turns: number;
  limits: { monthly_turns: number; daily_turns: number; turns_per_minute: number };
  by_channel: Record<string, number>;
  daily: { date: string; turns: number }[];
  subscription_ends_at?: string | null;
};

function channelLabel(channel: string): string {
  if (channel === "web") return "سایت";
  if (channel === "bale") return "بله";
  return "تلگرام";
}

function QuotaBar({ label, value, limit }: { label: string; value: number; limit: number }) {
  const percent = limit > 0 ? Math.min(100, Math.round((value / limit) * 100)) : 0;
  return (
    <div className="space-y-2">
      <div className="flex items-center justify-between text-sm">
        <span className="text-muted-foreground">{label}</span>
        <span className="font-medium">
          {value.toLocaleString("fa-IR")} / {limit.toLocaleString("fa-IR")}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-muted">
        <div
          className={cn(
            "h-full rounded-full",
            percent >= 90 ? "bg-destructive" : percent >= 70 ? "bg-amber-500" : "bg-primary"
          )}
          style={{ width: `${percent}%` }}
        />
      </div>
    </div>
  );
}

export default async function DashboardPage() {
  const token = await getSessionToken();
  const [res, usageRes, meRes] = await Promise.all([
    apiFetch("/api/reports/summary", token),
    apiFetch("/api/usage", token),
    apiFetch("/api/me", token),
  ]);
  if (meRes.ok) {
    const me = await meRes.json();
    if (!me.onboarding_completed_at) redirect("/onboarding");
  }
  const summary: Summary = res.ok
    ? await res.json()
    : { event_counts: {}, products: [], recent_conversations: [] };
  const usage: Usage | null = usageRes.ok ? await usageRes.json() : null;
  const eventCounts = summary.event_counts ?? {};

  const cards = [
    { label: "بازدید محصول", value: eventCounts.product_view ?? 0, icon: Eye },
    { label: "سوال متداول پرسیده‌شده", value: eventCounts.faq_asked ?? 0, icon: HelpCircle },
    {
      label: "کلیک روی لینک خرید",
      value: eventCounts.purchase_click ?? 0,
      icon: MousePointerClick,
    },
  ];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">داشبورد گزارش</h1>
        <p className="text-sm text-muted-foreground">عملکرد دستیار فروش در یک نگاه</p>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        {cards.map((c) => (
          <Card key={c.label}>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">
                {c.label}
              </CardTitle>
              <c.icon className="size-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold">{c.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      {usage && (
        <Card>
          <CardHeader className="flex flex-row items-center justify-between gap-2">
            <div className="space-y-1">
              <CardTitle>مصرف و سهمیه</CardTitle>
              <p className="text-sm text-muted-foreground">
                دوره{" "}
                {new Date(usage.period_start).toLocaleDateString("fa-IR", { timeZone: "UTC" })}{" "}
                تا{" "}
                {new Date(usage.period_end).toLocaleDateString("fa-IR", { timeZone: "UTC" })}
                {usage.subscription_ends_at && (
                  <>
                    {" "}
                    · اشتراک فعال تا{" "}
                    {new Date(usage.subscription_ends_at).toLocaleDateString("fa-IR", {
                      timeZone: "UTC",
                    })}
                  </>
                )}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-2">
              <Badge variant="secondary">پلن {usage.plan_label}</Badge>
              <Link
                href="/pricing"
                className="text-xs font-medium text-primary underline-offset-4 hover:underline"
              >
                ارتقای پلن
              </Link>
            </div>
          </CardHeader>
          <CardContent className="grid gap-6 md:grid-cols-3">
            <QuotaBar
              label="گفتگوهای این ماه"
              value={usage.month.turns}
              limit={usage.limits.monthly_turns}
            />
            <QuotaBar
              label="گفتگوهای امروز"
              value={usage.today_turns}
              limit={usage.limits.daily_turns}
            />
            <div className="space-y-1">
              <p className="text-sm text-muted-foreground">توکن مصرفی این ماه</p>
              <p className="text-2xl font-bold">
                {usage.month.total_tokens.toLocaleString("fa-IR")}
              </p>
              <p className="text-xs text-muted-foreground">
                ورودی {usage.month.prompt_tokens.toLocaleString("fa-IR")} · خروجی{" "}
                {usage.month.completion_tokens.toLocaleString("fa-IR")}
              </p>
              <p className="text-xs text-muted-foreground">
                هزینهٔ مدل این ماه: {usage.month.cost_toman.toLocaleString("fa-IR")} تومان
              </p>
            </div>
          </CardContent>
        </Card>
      )}

      <Card>
        <CardHeader>
          <CardTitle>عملکرد محصولات</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>محصول</TableHead>
                <TableHead>بازدید</TableHead>
                <TableHead>کلیک خرید</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {summary.products.map((p) => (
                <TableRow key={p.product_id}>
                  <TableCell className="font-medium">{p.title}</TableCell>
                  <TableCell>{p.views}</TableCell>
                  <TableCell>{p.purchase_clicks}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>گفتگوهای اخیر</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>مشتری</TableHead>
                <TableHead>کانال</TableHead>
                <TableHead>حالت</TableHead>
                <TableHead>تعداد پیام</TableHead>
                <TableHead>تاریخ</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {summary.recent_conversations.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>
                    {c.channel === "web" ? "مشتری سایت" : c.telegram_user_id ?? "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {channelLabel(c.channel)}
                  </TableCell>
                  <TableCell>
                    <Badge variant={c.mode === "sales" ? "default" : "secondary"}>
                      {c.mode === "sales" ? "فروش" : "مشاوره"}
                    </Badge>
                  </TableCell>
                  <TableCell>{c.message_count}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {new Date(c.created_at).toLocaleString("fa-IR")}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
