"use client";

import { useState, type ReactNode } from "react";
import { toast } from "sonner";
import { Loader2, Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  fa,
  platformFetch,
  responseError,
  toman,
  type PlatformPlan,
} from "@/components/platform/types";

function Field({
  label,
  hint,
  children,
}: {
  label: string;
  hint?: string;
  children: ReactNode;
}) {
  return (
    <div className="space-y-1.5">
      <Label className="text-xs">{label}</Label>
      {children}
      {hint && <p className="text-[11px] text-muted-foreground">{hint}</p>}
    </div>
  );
}

function PlanEditorCard({
  plan,
  onChanged,
}: {
  plan: PlatformPlan;
  onChanged: () => void;
}) {
  const [form, setForm] = useState({
    name: plan.name,
    description: plan.description,
    monthly_price_toman: String(plan.monthly_price_toman),
    discount_percent_3: String(plan.discount_percent_3),
    discount_percent_12: String(plan.discount_percent_12),
    monthly_turns: String(plan.monthly_turns),
    daily_turns: String(plan.daily_turns),
    turns_per_minute: String(plan.turns_per_minute),
    max_products: String(plan.max_products),
    max_faqs: String(plan.max_faqs),
    max_broadcasts_per_month: String(plan.max_broadcasts_per_month),
    sort_order: String(plan.sort_order),
    is_active: plan.is_active,
  });
  const [saving, setSaving] = useState(false);

  function set(field: keyof typeof form, value: string | boolean) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  const monthlyPrice = Number(form.monthly_price_toman) || 0;
  const d3 = Math.min(90, Math.max(0, Number(form.discount_percent_3) || 0));
  const d12 = Math.min(90, Math.max(0, Number(form.discount_percent_12) || 0));
  const preview3 = Math.round(monthlyPrice * 3 * (100 - d3) / 100);
  const preview12 = Math.round(monthlyPrice * 12 * (100 - d12) / 100);

  async function save() {
    const intFields = [
      "monthly_price_toman",
      "discount_percent_3",
      "discount_percent_12",
      "monthly_turns",
      "daily_turns",
      "turns_per_minute",
      "max_products",
      "max_faqs",
      "max_broadcasts_per_month",
      "sort_order",
    ] as const;
    const numbers: Record<string, number> = {};
    for (const key of intFields) {
      const n = Number(form[key]);
      if (form[key].trim() === "" || !Number.isInteger(n)) {
        toast.error("همهٔ مقادیر عددی باید عدد صحیح باشند");
        return;
      }
      numbers[key] = n;
    }
    if (!form.name.trim()) {
      toast.error("نام پلن الزامی است");
      return;
    }
    if (
      numbers.monthly_turns < 1 ||
      numbers.daily_turns < 1 ||
      numbers.turns_per_minute < 1
    ) {
      toast.error("محدودیت گفتگو (ماهانه، روزانه، دقیقه‌ای) باید حداقل ۱ باشد");
      return;
    }
    if (
      numbers.monthly_price_toman < 0 ||
      numbers.max_products < 0 ||
      numbers.max_faqs < 0 ||
      numbers.max_broadcasts_per_month < 0 ||
      numbers.sort_order < 0
    ) {
      toast.error("مقادیر محدودیت و قیمت نمی‌توانند منفی باشند");
      return;
    }
    if (
      numbers.discount_percent_3 < 0 ||
      numbers.discount_percent_3 > 90 ||
      numbers.discount_percent_12 < 0 ||
      numbers.discount_percent_12 > 90
    ) {
      toast.error("درصد تخفیف باید بین ۰ تا ۹۰ باشد");
      return;
    }

    setSaving(true);
    const res = await platformFetch(`/plans/${plan.key}`, {
      method: "PATCH",
      body: JSON.stringify({
        name: form.name.trim(),
        description: form.description.trim(),
        is_active: form.is_active,
        ...numbers,
      }),
    });
    setSaving(false);
    if (!res.ok) {
      toast.error(await responseError(res, "ذخیرهٔ پلن ناموفق بود"));
      return;
    }
    toast.success(`پلن «${form.name.trim()}» ذخیره شد`);
    onChanged();
  }

  return (
    <Card>
      <CardHeader className="flex flex-row flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <CardTitle>{plan.name}</CardTitle>
          <Badge variant="outline" dir="ltr">
            {plan.key}
          </Badge>
          {!plan.is_active && <Badge variant="destructive">غیرفعال</Badge>}
          <Badge variant="secondary">{fa(plan.active_subscriptions)} اشتراک فعال</Badge>
        </div>
        <p className="text-xs text-muted-foreground">
          قیمت فعلی: ۱ ماهه {toman(plan.price_1)} · ۳ ماهه {toman(plan.price_3)} · ۱۲ ماهه{" "}
          {toman(plan.price_12)}
        </p>
      </CardHeader>
      <CardContent className="space-y-5">
        <div className="grid gap-3 sm:grid-cols-[1fr_2fr]">
          <Field label="نام پلن">
            <Input value={form.name} onChange={(e) => set("name", e.target.value)} />
          </Field>
          <Field label="توضیح کوتاه (نمایش در صفحهٔ تعرفه‌ها)">
            <Input
              value={form.description}
              onChange={(e) => set("description", e.target.value)}
            />
          </Field>
        </div>

        <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
          <Field label="قیمت ماهانه (تومان)">
            <Input
              type="number"
              dir="ltr"
              min={0}
              value={form.monthly_price_toman}
              onChange={(e) => set("monthly_price_toman", e.target.value)}
            />
          </Field>
          <Field label="تخفیف ۳ ماهه (٪)">
            <Input
              type="number"
              dir="ltr"
              min={0}
              max={90}
              value={form.discount_percent_3}
              onChange={(e) => set("discount_percent_3", e.target.value)}
            />
          </Field>
          <Field label="تخفیف ۱۲ ماهه (٪)">
            <Input
              type="number"
              dir="ltr"
              min={0}
              max={90}
              value={form.discount_percent_12}
              onChange={(e) => set("discount_percent_12", e.target.value)}
            />
          </Field>
          <Field label="ترتیب نمایش">
            <Input
              type="number"
              dir="ltr"
              min={0}
              value={form.sort_order}
              onChange={(e) => set("sort_order", e.target.value)}
            />
          </Field>
        </div>

        <p className="rounded-lg bg-muted/50 px-3 py-2 text-xs text-muted-foreground">
          قیمت‌های محاسبه‌شده با مقادیر بالا: ۳ ماهه {toman(preview3)} · ۱۲ ماهه{" "}
          {toman(preview12)}
        </p>

        <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
          <Field label="گفتگو در ماه">
            <Input
              type="number"
              dir="ltr"
              min={1}
              value={form.monthly_turns}
              onChange={(e) => set("monthly_turns", e.target.value)}
            />
          </Field>
          <Field label="گفتگو در روز">
            <Input
              type="number"
              dir="ltr"
              min={1}
              value={form.daily_turns}
              onChange={(e) => set("daily_turns", e.target.value)}
            />
          </Field>
          <Field label="گفتگو در دقیقه">
            <Input
              type="number"
              dir="ltr"
              min={1}
              value={form.turns_per_minute}
              onChange={(e) => set("turns_per_minute", e.target.value)}
            />
          </Field>
          <Field label="سقف محصولات" hint="۰ = نامحدود">
            <Input
              type="number"
              dir="ltr"
              min={0}
              value={form.max_products}
              onChange={(e) => set("max_products", e.target.value)}
            />
          </Field>
          <Field label="سقف سوالات متداول" hint="۰ = نامحدود">
            <Input
              type="number"
              dir="ltr"
              min={0}
              value={form.max_faqs}
              onChange={(e) => set("max_faqs", e.target.value)}
            />
          </Field>
          <Field label="پیام همگانی در ماه" hint="۰ = بدون پیام همگانی">
            <Input
              type="number"
              dir="ltr"
              min={0}
              value={form.max_broadcasts_per_month}
              onChange={(e) => set("max_broadcasts_per_month", e.target.value)}
            />
          </Field>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3 border-t pt-4">
          <label className="flex cursor-pointer items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4 accent-primary"
              checked={form.is_active}
              onChange={(e) => set("is_active", e.target.checked)}
            />
            پلن فعال است و در صفحهٔ تعرفه‌ها نمایش داده می‌شود
          </label>
          <Button onClick={save} disabled={saving}>
            {saving ? <Loader2 className="animate-spin" /> : <Save />}
            ذخیرهٔ تغییرات
          </Button>
        </div>
        <p className="text-xs text-muted-foreground">
          ویرایش پلن فقط روی اشتراک‌های جدید اثر دارد؛ اشتراک‌های فعال محدودیت‌های زمان خرید خود را
          نگه می‌دارند.
        </p>
      </CardContent>
    </Card>
  );
}

export default function PlansPanel({
  plans,
  onChanged,
}: {
  plans: PlatformPlan[];
  onChanged: () => void;
}) {
  return (
    <div className="space-y-4">
      {plans.map((plan) => (
        <PlanEditorCard key={plan.key} plan={plan} onChanged={onChanged} />
      ))}
    </div>
  );
}
