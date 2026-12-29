import type { Metadata } from "next";
import Link from "next/link";
import { AlertCircle } from "lucide-react";
import { apiFetch } from "@/lib/api";
import PublicHeader from "@/components/public/PublicHeader";
import PublicFooter from "@/components/public/PublicFooter";
import PricingClient, { type PublicPlan } from "@/components/public/PricingClient";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "تعرفه‌ها | دستیار فروش هوشمند",
  description: "پلن‌های اشتراک دستیار فروش هوشمند؛ رایگان شروع کنید و متناسب با رشد فروشگاه ارتقا دهید.",
};

export default async function PricingPage() {
  let plans: PublicPlan[] = [];
  let failed = false;
  try {
    const res = await apiFetch("/api/public/plans", undefined);
    if (res.ok) {
      plans = await res.json();
    } else {
      failed = true;
    }
  } catch {
    failed = true;
  }

  return (
    <div className="flex min-h-screen flex-col bg-background">
      <PublicHeader />
      <main className="flex-1">
        <section className="border-b bg-muted/20 py-14 md:py-20">
          <div className="mx-auto max-w-3xl px-4 text-center">
            <h1 className="text-3xl font-extrabold tracking-tight md:text-4xl">
              تعرفه‌های دستیار فروش هوشمند
            </h1>
            <p className="mt-4 text-base leading-8 text-muted-foreground">
              با پلن رایگان شروع کنید و هر وقت فروشگاه‌تان رشد کرد، پلن مناسب را انتخاب کنید.
              همهٔ پلن‌ها شامل پاسخ‌گویی روی تلگرام و ویجت سایت هستند.
            </p>
          </div>
        </section>

        <section className="mx-auto max-w-6xl px-4 py-12 md:py-16">
          {failed ? (
            <div className="mx-auto flex max-w-md flex-col items-center gap-3 rounded-2xl border bg-background p-8 text-center">
              <AlertCircle className="size-8 text-destructive" />
              <p className="font-medium">دریافت تعرفه‌ها ناموفق بود</p>
              <p className="text-sm text-muted-foreground">لطفاً چند لحظه بعد دوباره تلاش کنید.</p>
              <Link href="/pricing" className="text-sm font-medium text-primary hover:underline">
                تلاش دوباره
              </Link>
            </div>
          ) : (
            <PricingClient plans={plans} />
          )}
        </section>
      </main>
      <PublicFooter />
    </div>
  );
}
