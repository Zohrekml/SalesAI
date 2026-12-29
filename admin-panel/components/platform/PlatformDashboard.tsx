"use client";

import { useCallback, useEffect, useState } from "react";
import { toast } from "sonner";
import {
  Activity,
  Building2,
  CircleDollarSign,
  Inbox,
  Loader2,
  Package,
  RefreshCw,
  Users,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import ShopsPanel from "@/components/platform/ShopsPanel";
import LeadsPanel from "@/components/platform/LeadsPanel";
import PlansPanel from "@/components/platform/PlansPanel";
import SubscriptionDialog from "@/components/platform/SubscriptionDialog";
import {
  fa,
  platformFetch,
  responseError,
  toman,
  type PlatformLead,
  type PlatformPlan,
  type PlatformShop,
  type PlatformSummary,
} from "@/components/platform/types";

type TabKey = "shops" | "leads" | "plans";

async function getJson<T>(res: Response, fallback: string): Promise<T> {
  if (!res.ok) throw new Error(await responseError(res, fallback));
  return (await res.json()) as T;
}

type DashboardData = {
  summary: PlatformSummary;
  shops: PlatformShop[];
  leads: PlatformLead[];
  plans: PlatformPlan[];
};

async function fetchDashboardData(): Promise<DashboardData> {
  const [summaryRes, shopsRes, leadsRes, plansRes] = await Promise.all([
    platformFetch("/summary"),
    platformFetch("/shops"),
    platformFetch("/leads"),
    platformFetch("/plans"),
  ]);
  const [summary, shops, leads, plans] = await Promise.all([
    getJson<PlatformSummary>(summaryRes, "دریافت خلاصهٔ وضعیت ناموفق بود"),
    getJson<PlatformShop[]>(shopsRes, "دریافت لیست فروشگاه‌ها ناموفق بود"),
    getJson<PlatformLead[]>(leadsRes, "دریافت لیست درخواست‌ها ناموفق بود"),
    getJson<PlatformPlan[]>(plansRes, "دریافت لیست پلن‌ها ناموفق بود"),
  ]);
  return { summary, shops, leads, plans };
}

export default function PlatformDashboard() {
  const [summary, setSummary] = useState<PlatformSummary | null>(null);
  const [shops, setShops] = useState<PlatformShop[]>([]);
  const [leads, setLeads] = useState<PlatformLead[]>([]);
  const [plans, setPlans] = useState<PlatformPlan[]>([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [tab, setTab] = useState<TabKey>("shops");
  const [subscriptionShop, setSubscriptionShop] = useState<PlatformShop | null>(null);

  useEffect(() => {
    let cancelled = false;
    fetchDashboardData()
      .then((data) => {
        if (cancelled) return;
        setSummary(data.summary);
        setShops(data.shops);
        setLeads(data.leads);
        setPlans(data.plans);
        setError(null);
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        setError(err instanceof Error ? err.message : "خطا در دریافت اطلاعات");
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const refresh = useCallback(async () => {
    setRefreshing(true);
    try {
      const data = await fetchDashboardData();
      setSummary(data.summary);
      setShops(data.shops);
      setLeads(data.leads);
      setPlans(data.plans);
      setError(null);
    } catch (err) {
      toast.error(err instanceof Error ? err.message : "خطا در دریافت اطلاعات");
    } finally {
      setRefreshing(false);
    }
  }, []);

  const planNames = Object.fromEntries(plans.map((p) => [p.key, p.name]));

  const summaryCards = summary
    ? [
        { label: "فروشگاه‌ها", value: fa(summary.total_shops), icon: Building2 },
        {
          label: "اشتراک‌های فعال",
          value: fa(summary.active_subscriptions),
          icon: Users,
        },
        { label: "درخواست‌های جدید", value: fa(summary.new_leads), icon: Inbox },
        { label: "گفتگوهای این ماه", value: fa(summary.month_turns), icon: Activity },
        {
          label: "هزینهٔ مدل این ماه",
          value: toman(summary.month_cost_toman),
          icon: CircleDollarSign,
        },
        { label: "کل محصولات", value: fa(summary.total_products), icon: Package },
      ]
    : [];

  const tabs: { key: TabKey; label: string; count: number; alert?: boolean }[] = [
    { key: "shops", label: "فروشگاه‌ها", count: shops.length },
    { key: "leads", label: "درخواست‌ها", count: leads.length, alert: (summary?.new_leads ?? 0) > 0 },
    { key: "plans", label: "پلن‌ها و قیمت‌ها", count: plans.length },
  ];

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">نمای کلی پلتفرم</h1>
          <p className="mt-1 text-sm text-muted-foreground">
            وضعیت فروشگاه‌ها، درخواست‌های خرید و مصرف واقعی مدل
          </p>
        </div>
        <Button variant="outline" size="sm" disabled={refreshing} onClick={() => void refresh()}>
          {refreshing ? <Loader2 className="animate-spin" /> : <RefreshCw />}
          به‌روزرسانی
        </Button>
      </div>

      {error && (
        <div className="rounded-xl border border-destructive/30 bg-destructive/5 px-4 py-3 text-sm text-destructive">
          {error}
        </div>
      )}

      {loading ? (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {Array.from({ length: 6 }).map((_, i) => (
            <Skeleton key={i} className="h-28 rounded-xl" />
          ))}
        </div>
      ) : (
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
          {summaryCards.map(({ label, value, icon: Icon }) => (
            <Card key={label}>
              <CardHeader className="flex flex-row items-center justify-between gap-2 pb-2">
                <CardTitle className="text-xs font-medium text-muted-foreground">{label}</CardTitle>
                <Icon className="size-4 shrink-0 text-muted-foreground" />
              </CardHeader>
              <CardContent>
                <p className="text-lg font-bold">{value}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      )}

      <div className="flex flex-wrap items-center gap-1 rounded-xl border bg-background p-1">
        {tabs.map((t) => (
          <button
            key={t.key}
            type="button"
            onClick={() => setTab(t.key)}
            className={cn(
              "flex items-center gap-2 rounded-lg px-4 py-2 text-sm font-medium transition-colors",
              tab === t.key
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:bg-muted hover:text-foreground"
            )}
          >
            {t.label}
            <span
              className={cn(
                "rounded-full px-1.5 text-xs",
                tab === t.key
                  ? "bg-primary-foreground/20"
                  : t.alert
                    ? "bg-blue-100 text-blue-800"
                    : "bg-muted text-muted-foreground"
              )}
            >
              {fa(t.count)}
            </span>
          </button>
        ))}
      </div>

      {loading ? (
        <div className="space-y-3">
          <Skeleton className="h-40 rounded-xl" />
          <Skeleton className="h-40 rounded-xl" />
        </div>
      ) : tab === "shops" ? (
        <ShopsPanel
          shops={shops}
          onActivate={(shop) => setSubscriptionShop(shop)}
          onChanged={() => void refresh()}
        />
      ) : tab === "leads" ? (
        <LeadsPanel leads={leads} planNames={planNames} onChanged={() => void refresh()} />
      ) : (
        <PlansPanel plans={plans} onChanged={() => void refresh()} />
      )}

      <SubscriptionDialog
        open={subscriptionShop !== null}
        onOpenChange={(open) => {
          if (!open) setSubscriptionShop(null);
        }}
        shop={subscriptionShop}
        plans={plans}
        onActivated={() => void refresh()}
      />
    </div>
  );
}
