"use client";

import { useState, type FormEvent } from "react";
import Link from "next/link";
import { toast } from "sonner";
import { Check, Headphones, Loader2, PhoneCall, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";

export type PublicPlan = {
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
  price_1: number;
  price_3: number;
  price_12: number;
};

type Months = 1 | 3 | 12;

const DURATIONS: { months: Months; label: string; hint: string }[] = [
  { months: 1, label: "۱ ماهه", hint: "انعطاف کامل" },
  { months: 3, label: "۳ ماهه", hint: "تخفیف دوره‌ای" },
  { months: 12, label: "۱۲ ماهه", hint: "بیشترین تخفیف" },
];

function priceOf(plan: PublicPlan, months: Months): number {
  if (months === 1) return plan.price_1;
  if (months === 3) return plan.price_3;
  return plan.price_12;
}

function discountOf(plan: PublicPlan, months: Months): number {
  if (months === 1) return 0;
  if (months === 3) return plan.discount_percent_3;
  return plan.discount_percent_12;
}

function fa(value: number): string {
  return value.toLocaleString("fa-IR");
}

function toman(value: number): string {
  return `${fa(value)} تومان`;
}

function extractErrorMessage(data: unknown, fallback: string): string {
  const detail = (data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) {
    return String(detail[0].msg).replace(/^Value error,\s*/, "");
  }
  return fallback;
}

const FAQS = [
  {
    q: "آیا برای شروع نیاز به پرداخت دارم؟",
    a: "نه! پلن رایگان امکان تست دستیار با ظرفیت محدود را می‌دهد. برای شروع کافی است فروشگاه خود را ثبت کنید.",
  },
  {
    q: "پرداخت و فعال‌سازی اشتراک چگونه است؟",
    a: "پس از ثبت درخواست، همکاران ما با شما تماس می‌گیرند. بعد از هماهنگی و پرداخت، اشتراک پلن انتخابی توسط پشتیبانی فعال می‌شود.",
  },
  {
    q: "دستیار روی چه کانال‌هایی کار می‌کند؟",
    a: "روی ربات تلگرام فروشگاه شما و همچنین ویجت چت سایت؛ هر دو از داخل پنل مدیریت فعال می‌شوند.",
  },
  {
    q: "اگر بعداً بخواهم پلن را عوض کنم چه؟",
    a: "در هر زمان می‌توانید با پشتیبانی درخواست ارتقا دهید. محدودیت‌های پلن در لحظهٔ فعال‌سازی ثبت می‌شوند و تا پایان دوره ثابت می‌مانند.",
  },
];

function LeadForm({
  plans,
  initialPlanKey,
  initialMonths,
  onClose,
}: {
  plans: PublicPlan[];
  initialPlanKey: string;
  initialMonths: Months;
  onClose: () => void;
}) {
  const [form, setForm] = useState({
    full_name: "",
    mobile: "",
    shop_name: "",
    shop_url: "",
    plan_key: initialPlanKey || plans[0]?.key || "",
    months: initialMonths as Months,
    message: "",
  });
  const [saving, setSaving] = useState(false);
  const [result, setResult] = useState<{ quoted_price_toman: number; message: string } | null>(
    null
  );

  const selectedPlan = plans.find((p) => p.key === form.plan_key);
  const quotedPrice = selectedPlan ? priceOf(selectedPlan, form.months) : 0;
  const valid =
    form.full_name.trim().length >= 2 &&
    form.mobile.trim().length >= 10 &&
    form.shop_name.trim().length >= 2 &&
    !!selectedPlan;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    setSaving(true);
    const res = await fetch("/api/leads", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        full_name: form.full_name.trim(),
        mobile: form.mobile.trim(),
        shop_name: form.shop_name.trim(),
        shop_url: form.shop_url.trim() || null,
        plan_key: form.plan_key,
        months: form.months,
        message: form.message.trim(),
      }),
    });
    setSaving(false);
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      toast.error(extractErrorMessage(data, "ثبت درخواست ناموفق بود"));
      return;
    }
    setResult(data);
  }

  if (result) {
    return (
      <div className="space-y-4 py-2 text-center">
        <div className="mx-auto flex size-14 items-center justify-center rounded-full bg-emerald-100 text-emerald-700">
          <Check className="size-7" />
        </div>
        <div className="space-y-2">
          <h3 className="text-lg font-semibold">درخواست شما ثبت شد</h3>
          <p className="text-sm leading-7 text-muted-foreground">{result.message}</p>
          {result.quoted_price_toman > 0 && (
            <p className="text-sm">
              مبلغ پلن انتخاب‌شده:{" "}
              <span className="font-semibold">{toman(result.quoted_price_toman)}</span>
            </p>
          )}
        </div>
        <div className="flex flex-wrap justify-center gap-2 pt-2">
          <Button onClick={onClose}>بستن</Button>
          <Button variant="outline" nativeButton={false} render={<Link href="/register" />}>
            ساخت فروشگاه رایگان
          </Button>
        </div>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="space-y-4">
      <DialogHeader>
        <DialogTitle>درخواست خرید / مشاوره</DialogTitle>
        <DialogDescription>
          فرم را پر کنید؛ برای هماهنگی و فعال‌سازی اشتراک با شما تماس می‌گیریم.
        </DialogDescription>
      </DialogHeader>

      <div className="grid gap-3 sm:grid-cols-2">
        <div className="space-y-2">
          <Label htmlFor="lead-name">نام و نام خانوادگی *</Label>
          <Input
            id="lead-name"
            required
            minLength={2}
            value={form.full_name}
            onChange={(e) => setForm({ ...form, full_name: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="lead-mobile">شماره موبایل *</Label>
          <Input
            id="lead-mobile"
            required
            inputMode="tel"
            dir="ltr"
            placeholder="09121234567"
            value={form.mobile}
            onChange={(e) => setForm({ ...form, mobile: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="lead-shop">نام فروشگاه *</Label>
          <Input
            id="lead-shop"
            required
            minLength={2}
            value={form.shop_name}
            onChange={(e) => setForm({ ...form, shop_name: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="lead-url">آدرس سایت فروشگاه (اختیاری)</Label>
          <Input
            id="lead-url"
            dir="ltr"
            placeholder="https://example.com"
            value={form.shop_url}
            onChange={(e) => setForm({ ...form, shop_url: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label>پلن *</Label>
          <Select
            value={form.plan_key}
            onValueChange={(value) => {
              if (typeof value === "string") setForm({ ...form, plan_key: value });
            }}
          >
            <SelectTrigger className="w-full">
              <SelectValue placeholder="انتخاب پلن">
                {(value: string | null) =>
                  plans.find((p) => p.key === value)?.name ?? "انتخاب پلن"
                }
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              {plans.map((p) => (
                <SelectItem key={p.key} value={p.key}>
                  {p.name}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
        <div className="space-y-2">
          <Label>مدت اشتراک *</Label>
          <Select
            value={String(form.months)}
            onValueChange={(value) => {
              if (value === "1" || value === "3" || value === "12") {
                setForm({ ...form, months: Number(value) as Months });
              }
            }}
          >
            <SelectTrigger className="w-full">
              <SelectValue placeholder="انتخاب مدت">
                {(value: string | null) => {
                  const found = DURATIONS.find((d) => String(d.months) === value);
                  return found ? `${found.label} — ${found.hint}` : "انتخاب مدت";
                }}
              </SelectValue>
            </SelectTrigger>
            <SelectContent>
              {DURATIONS.map((d) => (
                <SelectItem key={d.months} value={String(d.months)}>
                  {d.label} — {d.hint}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </div>
      </div>

      <div className="space-y-2">
        <Label htmlFor="lead-message">توضیحات (اختیاری)</Label>
        <Textarea
          id="lead-message"
          rows={3}
          placeholder="دربارهٔ فروشگاه یا نیازتان بنویسید"
          value={form.message}
          onChange={(e) => setForm({ ...form, message: e.target.value })}
        />
      </div>

      {selectedPlan && (
        <div className="flex items-center justify-between rounded-xl border bg-muted/40 px-4 py-3 text-sm">
          <span className="text-muted-foreground">
            {selectedPlan.name} ·{" "}
            {DURATIONS.find((d) => d.months === form.months)?.label}
          </span>
          <span className="font-semibold">
            {quotedPrice > 0 ? toman(quotedPrice) : "رایگان"}
          </span>
        </div>
      )}

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          انصراف
        </Button>
        <Button type="submit" disabled={saving || !valid}>
          {saving && <Loader2 className="animate-spin" />}
          {saving ? "در حال ارسال..." : "ارسال درخواست"}
        </Button>
      </DialogFooter>
    </form>
  );
}

export default function PricingClient({ plans }: { plans: PublicPlan[] }) {
  const [months, setMonths] = useState<Months>(12);
  const [leadOpen, setLeadOpen] = useState(false);
  const [leadPlanKey, setLeadPlanKey] = useState("");
  const [leadMonths, setLeadMonths] = useState<Months>(12);

  function openLead(planKey: string) {
    setLeadPlanKey(planKey);
    setLeadMonths(months);
    setLeadOpen(true);
  }

  return (
    <div className="space-y-14">
      {/* Duration switch */}
      <div className="flex flex-col items-center gap-3">
        <div className="inline-flex rounded-xl border bg-muted/40 p-1">
          {DURATIONS.map((d) => (
            <button
              key={d.months}
              type="button"
              onClick={() => setMonths(d.months)}
              className={cn(
                "rounded-lg px-4 py-2 text-sm font-medium transition-colors",
                months === d.months
                  ? "bg-background text-foreground shadow-sm"
                  : "text-muted-foreground hover:text-foreground"
              )}
            >
              {d.label}
            </button>
          ))}
        </div>
        <p className="text-xs text-muted-foreground">
          {months === 1
            ? "قیمت ماهانه، بدون تخفیف دوره‌ای"
            : months === 3
              ? "قیمت کل ۳ ماه با تخفیف دوره‌ای"
              : "قیمت کل ۱۲ ماه با بیشترین تخفیف"}
        </p>
      </div>

      {plans.length === 0 ? (
        <p className="text-center text-muted-foreground">در حال حاضر پلن فعالی برای فروش وجود ندارد.</p>
      ) : (
        <div className="grid items-stretch gap-6 md:grid-cols-3">
          {plans.map((plan, index) => {
            const price = priceOf(plan, months);
            const discount = discountOf(plan, months);
            const monthly = months === 1 ? plan.monthly_price_toman : Math.round(price / months);
            const fullPrice = plan.monthly_price_toman * months;
            const highlighted = plan.monthly_price_toman > 0 && index === 1;
            const isFree = plan.monthly_price_toman === 0;
            return (
              <Card
                key={plan.key}
                className={cn(
                  "relative flex flex-col overflow-visible",
                  highlighted && "border-primary shadow-lg ring-1 ring-primary"
                )}
              >
                {highlighted && (
                  <Badge className="absolute -top-3 right-1/2 translate-x-1/2 px-3">
                    پیشنهاد محبوب
                  </Badge>
                )}
                <CardHeader className="space-y-3 pb-4">
                  <div className="flex items-start justify-between gap-2">
                    <div>
                      <h3 className="text-lg font-bold">{plan.name}</h3>
                      <p className="mt-1 min-h-10 text-sm leading-6 text-muted-foreground">
                        {plan.description}
                      </p>
                    </div>
                    {discount > 0 && (
                      <Badge variant="secondary" className="shrink-0">
                        {fa(discount)}٪ تخفیف
                      </Badge>
                    )}
                  </div>
                  <div className="space-y-1 pt-1">
                    <div className="flex items-baseline gap-1.5">
                      <span className="text-3xl font-extrabold tracking-tight">
                        {isFree ? "رایگان" : fa(price)}
                      </span>
                      {!isFree && <span className="text-sm text-muted-foreground">تومان</span>}
                    </div>
                    {!isFree && (
                      <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                        {months > 1 && discount > 0 && (
                          <span className="line-through">{fa(fullPrice)}</span>
                        )}
                        <span>
                          {months === 1
                            ? "برای ۱ ماه"
                            : `معادل ماهانه ${toman(monthly)}`}
                        </span>
                      </div>
                    )}
                  </div>
                </CardHeader>
                <CardContent className="flex flex-1 flex-col gap-5">
                  <ul className="flex-1 space-y-2.5 text-sm">
                    {[
                      `${fa(plan.monthly_turns)} گفتگو در ماه`,
                      `${fa(plan.daily_turns)} گفتگو در روز`,
                      plan.max_products > 0
                        ? `تا ${fa(plan.max_products)} محصول`
                        : "محصولات نامحدود",
                      plan.max_faqs > 0
                        ? `تا ${fa(plan.max_faqs)} سوال متداول`
                        : "سوالات متداول نامحدود",
                      "پاسخ‌گویی روی تلگرام و ویجت سایت",
                    ].map((feature) => (
                      <li key={feature} className="flex items-start gap-2">
                        <Check className="mt-1 size-4 shrink-0 text-emerald-600" />
                        <span>{feature}</span>
                      </li>
                    ))}
                  </ul>
                  {isFree ? (
                    <Button
                      variant="outline"
                      size="lg"
                      className="w-full"
                      nativeButton={false}
                      render={<Link href="/register" />}
                    >
                      شروع رایگان
                    </Button>
                  ) : (
                    <Button
                      variant={highlighted ? "default" : "outline"}
                      size="lg"
                      className="w-full"
                      onClick={() => openLead(plan.key)}
                    >
                      درخواست این پلن
                    </Button>
                  )}
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}

      {/* Consultation banner */}
      <div className="flex flex-col items-center justify-between gap-4 rounded-2xl border bg-muted/30 p-6 text-center md:flex-row md:text-right">
        <div className="flex items-center gap-4">
          <span className="hidden size-12 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary md:flex">
            <Headphones className="size-6" />
          </span>
          <div>
            <h3 className="font-semibold">مطمئن نیستید کدام پلن مناسب فروشگاه شماست؟</h3>
            <p className="mt-1 text-sm text-muted-foreground">
              شماره‌تان را بگذارید تا کارشناسان ما رایگان مشاوره بدهند و پلن مناسب را پیشنهاد کنند.
            </p>
          </div>
        </div>
        <Button
          variant="outline"
          size="lg"
          className="shrink-0"
          onClick={() => openLead(plans.find((p) => p.monthly_price_toman > 0)?.key ?? plans[0]?.key ?? "")}
        >
          <PhoneCall />
          درخواست مشاوره
        </Button>
      </div>

      {/* FAQ */}
      <div className="mx-auto max-w-3xl">
        <h2 className="mb-6 text-center text-2xl font-bold tracking-tight">سوالات پرتکرار</h2>
        <div className="space-y-3">
          {FAQS.map((item) => (
            <details
              key={item.q}
              className="group rounded-xl border bg-background px-5 py-4 open:bg-muted/20"
            >
              <summary className="flex cursor-pointer list-none items-center justify-between gap-4 text-sm font-medium">
                <span className="flex items-center gap-2">
                  <Sparkles className="size-4 text-primary" />
                  {item.q}
                </span>
                <span className="text-lg text-muted-foreground transition-transform group-open:rotate-45">
                  +
                </span>
              </summary>
              <p className="mt-3 text-sm leading-7 text-muted-foreground">{item.a}</p>
            </details>
          ))}
        </div>
      </div>

      <Dialog
        open={leadOpen}
        onOpenChange={(open) => {
          setLeadOpen(open);
        }}
      >
        <DialogContent className="sm:max-w-lg">
          {leadOpen && (
            <LeadForm
              key={`${leadPlanKey}-${leadMonths}`}
              plans={plans}
              initialPlanKey={leadPlanKey}
              initialMonths={leadMonths}
              onClose={() => setLeadOpen(false)}
            />
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
