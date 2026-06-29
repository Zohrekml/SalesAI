"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Textarea } from "@/components/ui/textarea";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { Shop } from "@/components/settings/types";

const SPECIALTY_OPTIONS = ["فروش", "پشتیبانی فنی", "مشاوره محصول", "پیگیری سفارش"];

export default function InstructionsTab({ shop }: { shop: Shop }) {
  const router = useRouter();
  const [specialties, setSpecialties] = useState(shop.specialties);
  const [rules, setRules] = useState(shop.communication_rules);
  const [saving, setSaving] = useState(false);

  function toggleSpecialty(option: string) {
    setSpecialties(
      specialties.includes(option)
        ? specialties.filter((s) => s !== option)
        : [...specialties, option]
    );
  }

  async function save() {
    setSaving(true);
    const res = await fetch("/api/proxy/shop", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ specialties, communication_rules: rules }),
    });

    setSaving(false);
    if (!res.ok) {
      toast.error("ذخیره ناموفق بود");
      return;
    }
    toast.success("تغییرات ذخیره شد");
    router.refresh();
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight">دستورالعمل‌های بات</h2>
        <p className="text-sm text-muted-foreground">
          نحوه رفتار و حوزه‌های فعالیت دستیار فروش را مشخص کنید
        </p>
      </div>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>تخصص</CardTitle>
          <CardDescription>تخصص‌هایی که بات باید رسیدگی کند را انتخاب کنید</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {SPECIALTY_OPTIONS.map((option) => {
            const active = specialties.includes(option);
            return (
              <button
                key={option}
                type="button"
                onClick={() => toggleSpecialty(option)}
                className={cn(
                  "rounded-full border px-3 py-1 text-sm transition-colors",
                  active
                    ? "border-primary bg-primary text-primary-foreground"
                    : "border-border bg-background text-foreground hover:bg-muted"
                )}
              >
                {option}
              </button>
            );
          })}
        </CardContent>
      </Card>

      <Card className="max-w-2xl">
        <CardHeader>
          <CardTitle>قوانین ارتباطی</CardTitle>
          <CardDescription>قوانین سفارشی برای بات خود اضافه کنید</CardDescription>
        </CardHeader>
        <CardContent>
          <Textarea rows={5} value={rules} onChange={(e) => setRules(e.target.value)} />
        </CardContent>
      </Card>

      <Button onClick={save} disabled={saving}>
        {saving && <Loader2 className="animate-spin" />}
        {saving ? "در حال ذخیره..." : "ذخیره تغییرات"}
      </Button>
    </div>
  );
}
