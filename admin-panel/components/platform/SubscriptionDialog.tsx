"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Loader2 } from "lucide-react";
import { Button } from "@/components/ui/button";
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
import {
  fa,
  formatDate,
  platformFetch,
  responseError,
  toman,
  type PlatformPlan,
  type PlatformShop,
} from "@/components/platform/types";

const MONTH_OPTIONS = [
  { months: 1, label: "۱ ماهه" },
  { months: 3, label: "۳ ماهه" },
  { months: 12, label: "۱۲ ماهه" },
];

function planPrice(plan: PlatformPlan, months: number): number {
  if (months === 3) return plan.price_3;
  if (months === 12) return plan.price_12;
  return plan.price_1;
}

function SubscriptionForm({
  shop,
  plans,
  onClose,
  onActivated,
}: {
  shop: PlatformShop;
  plans: PlatformPlan[];
  onClose: () => void;
  onActivated: () => void;
}) {
  const currentPlan = plans.find((p) => p.key === shop.effective_plan && p.is_active);
  const firstPaidPlan = plans.find((p) => p.is_active && p.monthly_price_toman > 0);
  // Selling/renewing starts from the shop's current plan when it is a paid one; shops on the
  // free plan pre-select the first paid plan instead of the free one.
  const defaultPlan =
    (currentPlan && currentPlan.monthly_price_toman > 0 ? currentPlan : undefined) ??
    firstPaidPlan ??
    currentPlan ??
    plans.find((p) => p.is_active) ??
    plans[0];
  const [planKey, setPlanKey] = useState(defaultPlan?.key ?? "");
  const [months, setMonths] = useState(1);
  const [priceInput, setPriceInput] = useState(
    defaultPlan ? String(planPrice(defaultPlan, 1)) : "0"
  );
  const [note, setNote] = useState("");
  const [saving, setSaving] = useState(false);

  const selectedPlan = plans.find((p) => p.key === planKey);
  const expectedPrice = selectedPlan ? planPrice(selectedPlan, months) : 0;

  function handlePlanChange(key: string) {
    setPlanKey(key);
    const plan = plans.find((p) => p.key === key);
    if (plan) setPriceInput(String(planPrice(plan, months)));
  }

  function handleMonthsChange(value: number) {
    setMonths(value);
    if (selectedPlan) setPriceInput(String(planPrice(selectedPlan, value)));
  }

  const priceNumber = Number(priceInput);
  const priceValid = Number.isFinite(priceNumber) && priceNumber >= 0;

  async function submit() {
    if (!selectedPlan || !priceValid) return;
    setSaving(true);
    const res = await platformFetch(`/shops/${shop.id}/subscriptions`, {
      method: "POST",
      body: JSON.stringify({
        plan_key: planKey,
        months,
        price_toman: Math.round(priceNumber),
        note: note.trim(),
      }),
    });
    setSaving(false);
    if (!res.ok) {
      toast.error(await responseError(res, "فعال‌سازی اشتراک ناموفق بود"));
      return;
    }
    toast.success(`اشتراک «${selectedPlan.name}» برای ${shop.name} فعال شد`);
    onClose();
    onActivated();
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>فعال‌سازی / تمدید اشتراک</DialogTitle>
        <DialogDescription>
          فروشگاه: <span className="font-medium text-foreground">{shop.name}</span> (
          <span dir="ltr">{shop.slug}</span>)
        </DialogDescription>
      </DialogHeader>

      {shop.subscription && (
        <div className="rounded-xl border border-amber-200 bg-amber-50 px-3 py-2 text-xs leading-6 text-amber-900 dark:border-amber-900/40 dark:bg-amber-950/30 dark:text-amber-200">
          اشتراک فعال فعلی: «{shop.subscription.plan_name}» تا {formatDate(shop.subscription.ends_at)}.
          با ثبت اشتراک جدید، اشتراک فعلی لغو و دورهٔ جدید از امروز محاسبه می‌شود.
        </div>
      )}

      <div className="space-y-3">
        <div className="grid gap-3 sm:grid-cols-2">
          <div className="space-y-2">
            <Label>پلن</Label>
            <Select
              value={planKey}
              onValueChange={(value) => {
                if (typeof value === "string") handlePlanChange(value);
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
                {plans
                  .filter((p) => p.is_active)
                  .map((p) => (
                    <SelectItem key={p.key} value={p.key}>
                      {p.name}
                    </SelectItem>
                  ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label>مدت</Label>
            <Select
              value={String(months)}
              onValueChange={(value) => {
                const m = Number(value);
                if (MONTH_OPTIONS.some((o) => o.months === m)) handleMonthsChange(m);
              }}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="انتخاب مدت">
                  {(value: string | null) =>
                    MONTH_OPTIONS.find((o) => String(o.months) === value)?.label ?? "انتخاب مدت"
                  }
                </SelectValue>
              </SelectTrigger>
              <SelectContent>
                {MONTH_OPTIONS.map((o) => (
                  <SelectItem key={o.months} value={String(o.months)}>
                    {o.label}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
        </div>

        <div className="space-y-2">
          <Label htmlFor="sub-price">مبلغ دریافتی (تومان)</Label>
          <Input
            id="sub-price"
            type="number"
            dir="ltr"
            min={0}
            value={priceInput}
            onChange={(e) => setPriceInput(e.target.value)}
          />
          <p className="text-xs text-muted-foreground">
            مبلغ پیش‌فرض طبق تعرفه: {toman(expectedPrice)} — در صورت تخفیف یا توافق دیگر می‌توانید
            تغییر دهید.
          </p>
        </div>

        {selectedPlan && (
          <div className="rounded-xl border bg-muted/40 px-4 py-3 text-xs leading-6 text-muted-foreground">
            محدودیت‌های ثبت‌شده روی این اشتراک: {fa(selectedPlan.monthly_turns)} گفتگو در ماه ·{" "}
            {fa(selectedPlan.daily_turns)} گفتگو در روز ·{" "}
            {selectedPlan.max_products > 0 ? `تا ${fa(selectedPlan.max_products)} محصول` : "محصولات نامحدود"}{" "}
            · {selectedPlan.max_faqs > 0 ? `تا ${fa(selectedPlan.max_faqs)} سوال متداول` : "سوالات نامحدود"}
            <br />
            این محدودیت‌ها در لحظهٔ فعال‌سازی کپی می‌شوند و ویرایش بعدی پلن روی این اشتراک اثری ندارد.
          </div>
        )}

        <div className="space-y-2">
          <Label htmlFor="sub-note">یادداشت (اختیاری)</Label>
          <Textarea
            id="sub-note"
            rows={2}
            placeholder="مثلاً: کارت به کارت، شمارهٔ پیگیری، توافق ویژه..."
            value={note}
            onChange={(e) => setNote(e.target.value)}
          />
        </div>
      </div>

      <DialogFooter>
        <Button type="button" variant="outline" onClick={onClose}>
          انصراف
        </Button>
        <Button
          type="button"
          onClick={submit}
          disabled={saving || !selectedPlan || !priceValid}
        >
          {saving && <Loader2 className="animate-spin" />}
          {saving ? "در حال ثبت..." : "ثبت و فعال‌سازی اشتراک"}
        </Button>
      </DialogFooter>
    </>
  );
}

export default function SubscriptionDialog({
  open,
  onOpenChange,
  shop,
  plans,
  onActivated,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  shop: PlatformShop | null;
  plans: PlatformPlan[];
  onActivated: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent className="sm:max-w-lg">
        {open && shop && (
          <SubscriptionForm
            key={`${shop.id}-${shop.subscription?.id ?? "none"}`}
            shop={shop}
            plans={plans}
            onClose={() => onOpenChange(false)}
            onActivated={onActivated}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
