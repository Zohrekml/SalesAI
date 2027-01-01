"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import {
  ArrowLeft,
  ArrowRight,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Globe,
  HelpCircle,
  Loader2,
  Package,
  Plus,
  Rocket,
  Send,
  Store,
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { cn } from "@/lib/utils";
import AddProductDialog from "@/components/settings/AddProductDialog";
import AddFaqDialog from "@/components/settings/AddFaqDialog";
import TagInput from "@/components/settings/shared/TagInput";
import type { Faq, Product, Shop } from "@/components/settings/types";

type TelegramChannel = {
  bot_username: string | null;
  telegram_code: string;
  start_link: string | null;
  shop_slug: string;
  bale_bot_username?: string | null;
  bale_start_link?: string | null;
};

type WebChannel = {
  is_active: boolean;
  allowed_origins: string[];
  public_base_url: string;
};

const STEPS = [
  { title: "اطلاعات کسب‌وکار", short: "نام و توضیح فروشگاه", icon: Store },
  { title: "اتصال کانال‌ها", short: "تلگرام و ویجت سایت", icon: Send },
  { title: "محصولات و سوالات", short: "اولین محصولات و FAQ", icon: Package },
  { title: "پایان", short: "ورود به داشبورد", icon: CheckCircle2 },
] as const;

function extractErrorMessage(data: unknown, fallback: string): string {
  const detail = (data as { detail?: unknown } | undefined)?.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail) && detail[0]?.msg) {
    return String(detail[0].msg).replace(/^Value error,\s*/, "");
  }
  return fallback;
}

async function copyValue(value: string, successMessage: string): Promise<void> {
  try {
    await navigator.clipboard.writeText(value);
    toast.success(successMessage);
  } catch {
    toast.error("کپی خودکار ممکن نشد؛ متن را دستی انتخاب و کپی کنید");
  }
}

function SummaryRow({
  ok,
  title,
  detail,
  onEdit,
}: {
  ok: boolean;
  title: string;
  detail: string;
  onEdit: () => void;
}) {
  return (
    <li className="flex flex-wrap items-start justify-between gap-3 rounded-xl border bg-background px-4 py-3">
      <div className="flex items-start gap-3">
        <span
          className={cn(
            "mt-0.5 flex size-6 shrink-0 items-center justify-center rounded-full",
            ok ? "bg-emerald-100 text-emerald-700" : "bg-amber-100 text-amber-700"
          )}
        >
          {ok ? <Check className="size-3.5" /> : <span className="text-xs font-bold">!</span>}
        </span>
        <div>
          <p className="text-sm font-medium">{title}</p>
          <p className="mt-0.5 text-xs leading-6 text-muted-foreground">{detail}</p>
        </div>
      </div>
      <button
        type="button"
        onClick={onEdit}
        className="text-xs font-medium text-primary underline-offset-4 hover:underline"
      >
        ویرایش
      </button>
    </li>
  );
}

export default function OnboardingWizard({
  shop,
  initialProducts,
  initialFaqs,
  telegram,
  webChannel,
}: {
  shop: Shop;
  initialProducts: Product[];
  initialFaqs: Faq[];
  telegram: TelegramChannel | null;
  webChannel: WebChannel | null;
}) {
  const router = useRouter();
  const [step, setStep] = useState(0);

  const [name, setName] = useState(shop.name);
  const [description, setDescription] = useState(shop.description ?? "");
  const [categories, setCategories] = useState<string[]>(shop.categories ?? []);
  const [supportInfo, setSupportInfo] = useState(shop.support_info ?? "");
  const [savingInfo, setSavingInfo] = useState(false);

  const [products, setProducts] = useState<Product[]>(initialProducts);
  const [faqs, setFaqs] = useState<Faq[]>(initialFaqs);
  const [productDialogOpen, setProductDialogOpen] = useState(false);
  const [faqDialogOpen, setFaqDialogOpen] = useState(false);
  const [finishing, setFinishing] = useState(false);

  const alreadyCompleted = Boolean(shop.onboarding_completed_at);
  const businessReady = name.trim().length > 0 && description.trim().length > 0;
  const telegramReady = Boolean(telegram?.start_link);
  const catalogReady = products.length > 0 || faqs.length > 0;

  const baseUrl = (webChannel?.public_base_url ?? "").replace(/\/$/, "");
  const widgetSnippet = baseUrl
    ? `<script src="${baseUrl}/widget.js" data-shop="${shop.slug.replace(/"/g, "&quot;")}"></script>`
    : "";

  async function saveBusinessInfo(): Promise<boolean> {
    setSavingInfo(true);
    const res = await fetch("/api/proxy/shop", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name: name.trim(),
        description: description.trim(),
        categories,
        support_info: supportInfo.trim(),
      }),
    });
    setSavingInfo(false);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      toast.error(extractErrorMessage(data, "ذخیرهٔ اطلاعات کسب‌وکار ناموفق بود"));
      return false;
    }
    toast.success("اطلاعات کسب‌وکار ذخیره شد");
    return true;
  }

  async function handleBusinessNext() {
    if (!name.trim()) {
      toast.error("نام کسب‌وکار را وارد کنید");
      return;
    }
    if (!description.trim()) {
      toast.error("توضیح کوتاه کسب‌وکار را وارد کنید");
      return;
    }
    if (await saveBusinessInfo()) {
      setStep(1);
      router.refresh();
    }
  }

  async function refreshCatalog() {
    const [pRes, fRes] = await Promise.all([
      fetch("/api/proxy/products"),
      fetch("/api/proxy/faqs"),
    ]);
    if (pRes.ok) setProducts((await pRes.json()) as Product[]);
    if (fRes.ok) setFaqs((await fRes.json()) as Faq[]);
  }

  async function finish() {
    setFinishing(true);
    const res = await fetch("/api/proxy/shop/onboarding/complete", { method: "POST" });
    setFinishing(false);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      toast.error(extractErrorMessage(data, "ثبت راه‌اندازی ناموفق بود"));
      return;
    }
    toast.success(
      alreadyCompleted ? "به داشبورد منتقل می‌شوید" : "راه‌اندازی فروشگاه با موفقیت کامل شد"
    );
    router.push("/dashboard");
    router.refresh();
  }

  return (
    <>
      <div className="space-y-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-2xl font-bold tracking-tight">راه‌اندازی فروشگاه</h1>
              {alreadyCompleted ? (
                <Badge variant="secondary" className="gap-1">
                  <Check className="size-3" />
                  تکمیل شده
                </Badge>
              ) : (
                <Badge variant="outline">۴ قدم تا شروع فروش</Badge>
              )}
            </div>
            <p className="mt-1 text-sm text-muted-foreground">
              در چند دقیقه فروشگاه‌تان را آماده کنید تا دستیار هوشمند شروع به پاسخ‌گویی کند.
            </p>
          </div>
          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={finishing}
            onClick={() => void finish()}
          >
            {finishing ? <Loader2 className="animate-spin" /> : null}
            {alreadyCompleted ? "بازگشت به داشبورد" : "بعداً تکمیل می‌کنم"}
          </Button>
        </div>

        <ol className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
          {STEPS.map((s, index) => {
            const Icon = s.icon;
            const done = index < step;
            const current = index === step;
            return (
              <li key={s.title}>
                <button
                  type="button"
                  disabled={index > step}
                  onClick={() => {
                    if (index <= step) setStep(index);
                  }}
                  className={cn(
                    "flex w-full items-center gap-3 rounded-xl border bg-background p-3 text-right transition-colors",
                    current && "border-primary ring-1 ring-primary",
                    done && "bg-muted/40 hover:bg-muted",
                    index > step && "opacity-60"
                  )}
                >
                  <span
                    className={cn(
                      "flex size-9 shrink-0 items-center justify-center rounded-full",
                      done
                        ? "bg-emerald-100 text-emerald-700"
                        : current
                          ? "bg-primary text-primary-foreground"
                          : "bg-muted text-muted-foreground"
                    )}
                  >
                    {done ? <Check className="size-4" /> : <Icon className="size-4" />}
                  </span>
                  <span className="min-w-0">
                    <span className="block text-sm font-medium">{s.title}</span>
                    <span className="block truncate text-xs text-muted-foreground">
                      {s.short}
                    </span>
                  </span>
                </button>
              </li>
            );
          })}
        </ol>

        {step === 0 && (
          <Card>
            <CardHeader>
              <CardTitle>اطلاعات کسب‌وکار</CardTitle>
              <CardDescription>
                دستیار از این اطلاعات برای معرفی فروشگاه شما به مشتریان استفاده می‌کند.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <div className="space-y-2">
                <Label htmlFor="ob-name">نام کسب‌وکار *</Label>
                <Input
                  id="ob-name"
                  value={name}
                  onChange={(e) => setName(e.target.value)}
                  placeholder="مثلاً: فروشگاه بیت"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="ob-description">توضیح کوتاه کسب‌وکار *</Label>
                <Textarea
                  id="ob-description"
                  rows={3}
                  value={description}
                  onChange={(e) => setDescription(e.target.value)}
                  placeholder="مثلاً: فروشگاه لوازم جانبی موبایل با ارسال سریع به سراسر کشور"
                />
                <p className="text-xs text-muted-foreground">
                  در یک یا دو جمله بگویید چه می‌فروشید و چه مزیتی دارید.
                </p>
              </div>
              <div className="space-y-2">
                <Label>دسته‌بندی محصولات</Label>
                <TagInput
                  value={categories}
                  onChange={setCategories}
                  placeholder="مثلاً: هدفون، پاوربانک (Enter بزنید)"
                />
              </div>
              <div className="space-y-2">
                <Label htmlFor="ob-support">اطلاعات پشتیبانی (اختیاری)</Label>
                <Textarea
                  id="ob-support"
                  rows={2}
                  value={supportInfo}
                  onChange={(e) => setSupportInfo(e.target.value)}
                  placeholder="شماره تماس، ساعت پاسخ‌گویی، آدرس فروشگاه..."
                />
              </div>
            </CardContent>
          </Card>
        )}

        {step === 1 && (
          <div className="space-y-4">
            <Card>
              <CardHeader>
                <div className="flex items-start gap-3">
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                    <Send className="size-5" />
                  </span>
                  <div>
                    <CardTitle className="text-base">ربات تلگرام فروشگاه</CardTitle>
                    <CardDescription>
                      مشتری‌ها با باز کردن لینک زیر و زدن Start، مستقیم به دستیار فروشگاه شما
                      وصل می‌شوند.
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-4">
                {telegram?.start_link ? (
                  <div className="space-y-2">
                    <Label>لینک اختصاصی فروشگاه شما</Label>
                    <div className="flex flex-col gap-2 sm:flex-row">
                      <Input
                        readOnly
                        dir="ltr"
                        value={telegram.start_link}
                        onFocus={(e) => e.currentTarget.select()}
                        className="h-9 flex-1 bg-muted/40 font-mono text-xs"
                      />
                      <div className="flex flex-wrap gap-2">
                        <Button
                          type="button"
                          variant="outline"
                          onClick={() =>
                            void copyValue(telegram.start_link!, "لینک ربات کپی شد")
                          }
                        >
                          <Copy />
                          کپی لینک
                        </Button>
                        <Button
                          type="button"
                          nativeButton={false}
                          render={
                            <a href={telegram.start_link} target="_blank" rel="noreferrer" />
                          }
                        >
                          <ExternalLink />
                          باز کردن در تلگرام
                        </Button>
                      </div>
                    </div>
                    {telegram.bot_username && (
                      <p className="text-xs text-muted-foreground">
                        ربات: <span dir="ltr">@{telegram.bot_username}</span> · کد فروشگاه:{" "}
                        <span dir="ltr" className="font-mono">
                          {telegram.telegram_code}
                        </span>
                      </p>
                    )}
                  </div>
                ) : (
                  <div className="space-y-2 rounded-xl border border-dashed bg-muted/30 p-4 text-sm text-muted-foreground">
                    <p>
                      نام کاربری ربات هنوز در تنظیمات سرور مشخص نشده است (متغیر{" "}
                      <code dir="ltr" className="font-mono text-xs">
                        TELEGRAM_BOT_USERNAME
                      </code>
                      ). کد اختصاصی فروشگاه شما:
                    </p>
                    <div className="flex flex-wrap items-center gap-2">
                      <code
                        dir="ltr"
                        className="rounded-md bg-background px-2 py-1 font-mono text-sm text-foreground ring-1 ring-border"
                      >
                        {telegram?.telegram_code ?? "—"}
                      </code>
                      {telegram?.telegram_code && (
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() =>
                            void copyValue(telegram.telegram_code, "کد کپی شد")
                          }
                        >
                          <Copy />
                          کپی کد
                        </Button>
                      )}
                    </div>
                    {telegram?.telegram_code && (
                      <p className="leading-6">
                        پس از تنظیم نام کاربری، لینک ربات به این شکل خواهد بود:{" "}
                        <code dir="ltr" className="break-all font-mono text-xs text-foreground">
                          https://t.me/&lt;bot_username&gt;?start={telegram.telegram_code}
                        </code>
                      </p>
                    )}
                  </div>
                )}
                <ol className="list-inside space-y-1.5 text-sm leading-6 text-muted-foreground">
                  <li>۱. روی «باز کردن در تلگرام» بزنید یا لینک را برای مشتریان بفرستید.</li>
                  <li>۲. در تلگرام دکمهٔ Start را بزنید تا پیام خوش‌آمد دستیار را ببینید.</li>
                  <li>۳. لینک را در بیو اینستاگرام، سایت یا تبلیغات‌تان قرار دهید.</li>
                </ol>
              </CardContent>
            </Card>

            {telegram?.bale_start_link && (
              <Card>
                <CardHeader>
                  <div className="flex items-start gap-3">
                    <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      <Send className="size-5" />
                    </span>
                    <div>
                      <CardTitle className="text-base">بازوی بله (اختیاری)</CardTitle>
                      <CardDescription>
                        اگر مشتری‌های شما از پیام‌رسان بله استفاده می‌کنند، همین لینک بازوی فروشگاه
                        شما در بله است.
                      </CardDescription>
                    </div>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  <div className="flex flex-col gap-2 sm:flex-row">
                    <Input
                      readOnly
                      dir="ltr"
                      value={telegram.bale_start_link}
                      onFocus={(e) => e.currentTarget.select()}
                      className="h-9 flex-1 bg-muted/40 font-mono text-xs"
                    />
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        onClick={() =>
                          void copyValue(telegram.bale_start_link!, "لینک بله کپی شد")
                        }
                      >
                        <Copy />
                        کپی لینک
                      </Button>
                      <Button
                        type="button"
                        nativeButton={false}
                        render={
                          <a href={telegram.bale_start_link} target="_blank" rel="noreferrer" />
                        }
                      >
                        <ExternalLink />
                        باز کردن در بله
                      </Button>
                    </div>
                  </div>
                  {telegram.bale_bot_username && (
                    <p className="text-xs text-muted-foreground">
                      بازو: <span dir="ltr">@{telegram.bale_bot_username}</span> · همان کد
                      اختصاصی فروشگاه (<span dir="ltr" className="font-mono">{telegram.telegram_code}</span>)
                    </p>
                  )}
                </CardContent>
              </Card>
            )}

            <Card>
              <CardHeader>
                <div className="flex items-start gap-3">
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-xl bg-primary/10 text-primary">
                    <Globe className="size-5" />
                  </span>
                  <div>
                    <CardTitle className="text-base">ویجت چت سایت (اختیاری)</CardTitle>
                    <CardDescription>
                      اگر سایت دارید، با قرار دادن کد زیر قبل از بستهٔ {"</body>"}، دستیار روی
                      سایت‌تان ظاهر می‌شود.
                    </CardDescription>
                  </div>
                </div>
              </CardHeader>
              <CardContent className="space-y-3">
                {widgetSnippet ? (
                  <>
                    <pre
                      dir="ltr"
                      className="overflow-x-auto rounded-lg border bg-muted/40 p-3 text-left font-mono text-xs"
                    >
                      {widgetSnippet}
                    </pre>
                    <div className="flex flex-wrap items-center gap-2">
                      <Button
                        type="button"
                        variant="outline"
                        size="sm"
                        onClick={() => void copyValue(widgetSnippet, "کد ویجت کپی شد")}
                      >
                        <Copy />
                        کپی کد
                      </Button>
                      <Button
                        type="button"
                        variant="ghost"
                        size="sm"
                        nativeButton={false}
                        render={<Link href="/settings?tab=widget" />}
                      >
                        تنظیم دامنه‌های مجاز
                      </Button>
                    </div>
                  </>
                ) : (
                  <p className="text-sm text-muted-foreground">
                    کد ویجت پس از تنظیم آدرس عمومی سرور در دسترس قرار می‌گیرد.
                  </p>
                )}
              </CardContent>
            </Card>
          </div>
        )}

        {step === 2 && (
          <>
            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base">
                      <Package className="size-4 text-muted-foreground" />
                      محصولات
                    </CardTitle>
                    <CardDescription>
                      {products.length > 0
                        ? `${products.length.toLocaleString("fa-IR")} محصول ثبت شده است`
                        : "هنوز محصولی ثبت نشده است"}
                    </CardDescription>
                  </div>
                  <Button type="button" size="sm" onClick={() => setProductDialogOpen(true)}>
                    <Plus />
                    افزودن محصول
                  </Button>
                </CardHeader>
                <CardContent className="space-y-3">
                  {products.length > 0 ? (
                    <ul className="space-y-2">
                      {products.slice(0, 6).map((product) => (
                        <li
                          key={product.id}
                          className="flex items-center justify-between gap-3 rounded-lg border bg-muted/20 px-3 py-2 text-sm"
                        >
                          <span className="min-w-0 truncate font-medium">{product.title}</span>
                          <span className="shrink-0 text-xs text-muted-foreground">
                            {Number(product.price).toLocaleString("fa-IR")} تومان
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="rounded-lg border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
                      با افزودن اولین محصول، دستیار می‌تواند آن را به مشتری‌ها معرفی کند.
                    </p>
                  )}
                  {products.length > 6 && (
                    <p className="text-xs text-muted-foreground">
                      و {products.length - 6} محصول دیگر...
                    </p>
                  )}
                  <p className="text-xs leading-6 text-muted-foreground">
                    برای افزودن گروهی با فایل اکسل، به صفحهٔ{" "}
                    <Link href="/products" className="font-medium text-primary hover:underline">
                      محصولات
                    </Link>{" "}
                    بروید.
                  </p>
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row flex-wrap items-start justify-between gap-2">
                  <div>
                    <CardTitle className="flex items-center gap-2 text-base">
                      <HelpCircle className="size-4 text-muted-foreground" />
                      سوالات متداول
                    </CardTitle>
                    <CardDescription>
                      {faqs.length > 0
                        ? `${faqs.length.toLocaleString("fa-IR")} سوال ثبت شده است`
                        : "هنوز سوالی ثبت نشده است"}
                    </CardDescription>
                  </div>
                  <Button type="button" size="sm" onClick={() => setFaqDialogOpen(true)}>
                    <Plus />
                    افزودن سوال
                  </Button>
                </CardHeader>
                <CardContent className="space-y-3">
                  {faqs.length > 0 ? (
                    <ul className="space-y-2">
                      {faqs.slice(0, 6).map((faq) => (
                        <li
                          key={faq.id}
                          className="truncate rounded-lg border bg-muted/20 px-3 py-2 text-sm"
                        >
                          {faq.question}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="rounded-lg border border-dashed px-3 py-6 text-center text-sm text-muted-foreground">
                      سوال‌های پرتکرار مشتری‌ها (ارسال، گارانتی، ساعت کاری...) را اینجا اضافه کنید.
                    </p>
                  )}
                  {faqs.length > 6 && (
                    <p className="text-xs text-muted-foreground">و {faqs.length - 6} سوال دیگر...</p>
                  )}
                </CardContent>
              </Card>
            </div>
            <p className="text-xs text-muted-foreground">
              می‌توانی این مرحله را رد کنی و بعداً از صفحهٔ محصولات و تنظیمات، محصول و سوال اضافه
              کنی.
            </p>
          </>
        )}

        {step === 3 && (
          <Card>
            <CardHeader>
              <CardTitle>فروشگاه شما آماده است!</CardTitle>
              <CardDescription>
                این خلاصهٔ راه‌اندازی است؛ هر زمان خواستی می‌توانی از پنل آن را تغییر دهی.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <ul className="space-y-2">
                <SummaryRow
                  ok={businessReady}
                  title="اطلاعات کسب‌وکار"
                  detail={
                    businessReady
                      ? "نام و توضیح فروشگاه ثبت شد"
                      : "نام یا توضیح فروشگاه کامل نیست"
                  }
                  onEdit={() => setStep(0)}
                />
                <SummaryRow
                  ok={telegramReady}
                  title="ربات تلگرام"
                  detail={
                    telegramReady
                      ? "لینک اختصاصی فروشگاه آماده است"
                      : "لینک ربات هنوز آماده نیست؛ کد اختصاصی فروشگاه در مرحلهٔ قبل نمایش داده شد"
                  }
                  onEdit={() => setStep(1)}
                />
                <SummaryRow
                  ok={catalogReady}
                  title="محصولات و سوالات متداول"
                  detail={
                    catalogReady
                      ? `${products.length.toLocaleString("fa-IR")} محصول و ${faqs.length.toLocaleString("fa-IR")} سوال متداول ثبت شده است`
                      : "هنوز محصول یا سوالی اضافه نشده؛ برای شروع بهتر است حداقل یک محصول اضافه کنی"
                  }
                  onEdit={() => setStep(2)}
                />
              </ul>
              <div className="rounded-xl border bg-muted/30 p-4 text-sm leading-7 text-muted-foreground">
                بعد از تکمیل، از داشبورد می‌توانی گفتگوهای مشتریان، آزمایشگاه (Playground) و
                تنظیمات لحن و ویجت را ببینی.
              </div>
            </CardContent>
          </Card>
        )}

        <div className="flex flex-wrap items-center justify-between gap-3">
          <Button
            type="button"
            variant="outline"
            disabled={step === 0}
            onClick={() => setStep((s) => Math.max(0, s - 1))}
          >
            <ArrowRight />
            مرحلهٔ قبل
          </Button>
          <div className="flex flex-wrap items-center gap-2">
            {step === 0 && (
              <Button
                type="button"
                onClick={() => void handleBusinessNext()}
                disabled={savingInfo}
              >
                {savingInfo ? <Loader2 className="animate-spin" /> : null}
                ذخیره و ادامه
                <ArrowLeft />
              </Button>
            )}
            {step === 1 && (
              <Button type="button" onClick={() => setStep(2)}>
                ادامه
                <ArrowLeft />
              </Button>
            )}
            {step === 2 && (
              <Button type="button" onClick={() => setStep(3)}>
                ادامه
                <ArrowLeft />
              </Button>
            )}
            {step === 3 && (
              <Button type="button" onClick={() => void finish()} disabled={finishing}>
                {finishing ? <Loader2 className="animate-spin" /> : <Rocket />}
                تکمیل و ورود به داشبورد
              </Button>
            )}
          </div>
        </div>
      </div>

      <AddProductDialog
        open={productDialogOpen}
        onOpenChange={setProductDialogOpen}
        editingProduct={null}
        onSaved={() => void refreshCatalog()}
      />
      <AddFaqDialog
        open={faqDialogOpen}
        onOpenChange={setFaqDialogOpen}
        editingFaq={null}
        onSaved={() => void refreshCatalog()}
      />
    </>
  );
}
