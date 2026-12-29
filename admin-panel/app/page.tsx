import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowLeft,
  BarChart3,
  Bot,
  Check,
  Globe,
  MessageCircle,
  Search,
  Send,
  ShieldCheck,
  ShoppingBag,
  Sparkles,
  Zap,
} from "lucide-react";
import PublicHeader from "@/components/public/PublicHeader";
import PublicFooter from "@/components/public/PublicFooter";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";

export const metadata: Metadata = {
  title: "دستیار فروش هوشمند | پاسخ‌گویی خودکار تلگرام و سایت",
  description:
    "دستیار فروش هوشمند فارسی: به سوالات مشتریان در تلگرام و سایت پاسخ می‌دهد، محصولات را معرفی می‌کند و فروش فروشگاه شما را افزایش می‌دهد.",
};

const FEATURES = [
  {
    icon: MessageCircle,
    title: "پاسخ‌گویی ۲۴ ساعته",
    description: "دستیار در تمام ساعات شبانه‌روز به سوالات مشتریان پاسخ می‌دهد و هیچ پیامی بی‌جواب نمی‌ماند.",
  },
  {
    icon: Send,
    title: "تلگرام و ویجت سایت",
    description: "روی ربات تلگرام و ویجت چت سایت فروشگاه شما فعال می‌شود؛ بدون نیاز به کدنویسی.",
  },
  {
    icon: Search,
    title: "جستجوی معنایی محصولات",
    description: "حتی وقتی مشتری نام دقیق محصول را نمی‌داند، محصولات مناسب بودجه و نیازش را پیدا می‌کند.",
  },
  {
    icon: ShoppingBag,
    title: "راهنمای خرید تا پرداخت",
    description: "محصولات را با قیمت و لینک خرید معرفی می‌کند و مشتری را تا مرحلهٔ خرید همراهی می‌کند.",
  },
  {
    icon: BarChart3,
    title: "گزارش‌های فروش",
    description: "بازدید محصولات، کلیک‌های خرید، گفتگوهای اخیر و مصرف دستیار را در پنل مدیریت ببینید.",
  },
  {
    icon: ShieldCheck,
    title: "ثبت‌نام و پنل اختصاصی",
    description: "هر فروشگاه داده‌ها، تنظیمات و مشتریان خودش را دارد؛ کاملاً جدا و امن.",
  },
];

const STEPS = [
  {
    icon: Sparkles,
    title: "فروشگاه را بسازید",
    description: "در چند ثانیه ثبت‌نام کنید و اطلاعات کسب‌وکارتان را وارد کنید.",
  },
  {
    icon: Globe,
    title: "محصولات را اضافه کنید",
    description: "محصولات و سوالات متداول را دستی یا با فایل اکسل وارد کنید و ربات و ویجت را فعال کنید.",
  },
  {
    icon: Zap,
    title: "شروع به فروش کنید",
    description: "دستیار از همان لحظه به مشتریان پاسخ می‌دهد و شما نتیجه را در داشبورد می‌بینید.",
  },
];

function ChatMockup() {
  return (
    <div className="relative mx-auto w-full max-w-md">
      <div className="absolute -inset-4 -z-10 rounded-[2rem] bg-gradient-to-tr from-primary/10 via-muted to-transparent blur-2xl" />
      <div className="overflow-hidden rounded-2xl border bg-background shadow-xl">
        <div className="flex items-center gap-2 border-b bg-muted/50 px-4 py-3">
          <span className="flex size-8 items-center justify-center rounded-full bg-primary text-primary-foreground">
            <Bot className="size-4" />
          </span>
          <div>
            <p className="text-sm font-semibold">دستیار فروش فروشگاه</p>
            <p className="text-xs text-emerald-600">آنلاین · پاسخ فوری</p>
          </div>
        </div>
        <div className="space-y-3 p-4 text-sm">
          <div className="ms-auto w-fit max-w-[85%] rounded-2xl rounded-tl-sm bg-primary px-4 py-2 text-primary-foreground">
            سلام، هدفون خوب زیر ۲ میلیون تومان دارید؟
          </div>
          <div className="w-fit max-w-[90%] rounded-2xl rounded-tr-sm bg-muted px-4 py-2 leading-7">
            سلام! بله، دو مدل عالی زیر بودجهٔ شما داریم:
            <div className="mt-2 space-y-2">
              <div className="flex items-center justify-between gap-4 rounded-xl border bg-background px-3 py-2">
                <span className="font-medium">هدفون بی‌سیم BS</span>
                <span className="whitespace-nowrap text-xs text-muted-foreground">۸۵۰٬۰۰۰ تومان</span>
              </div>
              <div className="flex items-center justify-between gap-4 rounded-xl border bg-background px-3 py-2">
                <span className="font-medium">هدفون MAX</span>
                <span className="whitespace-nowrap text-xs text-muted-foreground">۱٬۲۰۰٬۰۰۰ تومان</span>
              </div>
            </div>
            <p className="mt-2 text-xs text-muted-foreground">کدام را می‌پسندید؟ می‌توانم لینک خریدش را بفرستم.</p>
          </div>
        </div>
      </div>
    </div>
  );
}

export default function LandingPage() {
  return (
    <div className="flex min-h-screen flex-col bg-background">
      <PublicHeader />

      <main className="flex-1">
        {/* Hero */}
        <section className="relative overflow-hidden">
          <div className="absolute inset-0 -z-10 bg-[radial-gradient(ellipse_at_top,var(--tw-gradient-stops))] from-primary/5 via-background to-background" />
          <div className="mx-auto grid max-w-6xl items-center gap-12 px-4 py-16 md:grid-cols-2 md:py-24">
            <div className="space-y-6">
              <span className="inline-flex items-center gap-1.5 rounded-full border bg-background px-3 py-1 text-xs font-medium text-muted-foreground">
                <Sparkles className="size-3.5 text-primary" />
                دستیار فروش هوشمند فارسی برای فروشگاه‌ها
              </span>
              <h1 className="text-3xl font-extrabold leading-[1.35] tracking-tight md:text-5xl md:leading-[1.3]">
                مشتری‌هایتان را هیچ‌وقت{" "}
                <span className="text-primary">بی‌جواب</span> نگذارید
              </h1>
              <p className="max-w-lg text-base leading-8 text-muted-foreground md:text-lg">
                دستیار هوشمند فروش، به سوالات مشتریان در تلگرام و سایت فروشگاه شما پاسخ می‌دهد،
                محصولات مناسب را معرفی می‌کند و راه خرید را نشان می‌دهد — ۲۴ ساعته و به زبان فارسی.
              </p>
              <div className="flex flex-wrap items-center gap-3">
                <Button size="lg" className="h-11 px-5 text-sm" nativeButton={false} render={<Link href="/register" />}>
                  شروع رایگان
                  <ArrowLeft />
                </Button>
                <Button
                  size="lg"
                  variant="outline"
                  className="h-11 px-5 text-sm"
                  nativeButton={false} render={<Link href="/pricing" />}
                >
                  مشاهدهٔ تعرفه‌ها
                </Button>
              </div>
              <ul className="flex flex-wrap gap-x-5 gap-y-2 text-sm text-muted-foreground">
                {["راه‌اندازی در چند دقیقه", "ویجت آمادهٔ سایت", "پلن رایگان برای شروع"].map((item) => (
                  <li key={item} className="flex items-center gap-1.5">
                    <Check className="size-4 text-emerald-600" />
                    {item}
                  </li>
                ))}
              </ul>
            </div>
            <ChatMockup />
          </div>
        </section>

        {/* Features */}
        <section id="features" className="border-t bg-muted/20 py-16 md:py-24">
          <div className="mx-auto max-w-6xl px-4">
            <div className="mx-auto mb-12 max-w-2xl text-center">
              <h2 className="text-2xl font-bold tracking-tight md:text-3xl">
                هر چیزی که برای فروش بیشتر نیاز دارید
              </h2>
              <p className="mt-3 text-muted-foreground">
                یک دستیار فروش تمام‌عیار که به‌جای شما با مشتری‌ها گفتگو می‌کند.
              </p>
            </div>
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, description }) => (
                <Card key={title} className="border-muted-foreground/10">
                  <CardContent className="space-y-3 pt-6">
                    <span className="flex size-10 items-center justify-center rounded-lg bg-primary/10 text-primary">
                      <Icon className="size-5" />
                    </span>
                    <h3 className="font-semibold">{title}</h3>
                    <p className="text-sm leading-7 text-muted-foreground">{description}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
          </div>
        </section>

        {/* How it works */}
        <section id="how-it-works" className="py-16 md:py-24">
          <div className="mx-auto max-w-6xl px-4">
            <div className="mx-auto mb-12 max-w-2xl text-center">
              <h2 className="text-2xl font-bold tracking-tight md:text-3xl">در سه قدم شروع کنید</h2>
              <p className="mt-3 text-muted-foreground">بدون دانش فنی؛ همه‌چیز از داخل پنل مدیریت انجام می‌شود.</p>
            </div>
            <div className="grid gap-6 md:grid-cols-3">
              {STEPS.map(({ icon: Icon, title, description }, index) => (
                <div key={title} className="relative rounded-2xl border bg-background p-6">
                  <div className="mb-4 flex items-center justify-between">
                    <span className="flex size-11 items-center justify-center rounded-xl bg-primary/10 text-primary">
                      <Icon className="size-5" />
                    </span>
                    <span className="text-3xl font-extrabold text-muted-foreground/20">
                      {index + 1}
                    </span>
                  </div>
                  <h3 className="mb-2 font-semibold">{title}</h3>
                  <p className="text-sm leading-7 text-muted-foreground">{description}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* CTA */}
        <section className="pb-16 md:pb-24">
          <div className="mx-auto max-w-6xl px-4">
            <div className="overflow-hidden rounded-3xl bg-primary px-6 py-12 text-center text-primary-foreground md:px-12">
              <h2 className="text-2xl font-bold md:text-3xl">امروز اولین مشتری‌تان را با دستیار هوشمند جواب دهید</h2>
              <p className="mx-auto mt-3 max-w-xl text-sm leading-7 text-primary-foreground/80">
                ساخت فروشگاه رایگان است و برای شروع به کارت بانکی نیازی ندارید. هر وقت فروش‌تان رشد کرد،
                پلن مناسب را انتخاب کنید.
              </p>
              <div className="mt-7 flex flex-wrap items-center justify-center gap-3">
                <Button
                  size="lg"
                  variant="secondary"
                  className="h-11 px-6"
                  nativeButton={false} render={<Link href="/register" />}
                >
                  ساخت فروشگاه رایگان
                  <ArrowLeft />
                </Button>
                <Button
                  size="lg"
                  variant="outline"
                  className="h-11 border-primary-foreground/30 bg-transparent px-6 text-primary-foreground hover:bg-primary-foreground/10 hover:text-primary-foreground"
                  nativeButton={false} render={<Link href="/pricing" />}
                >
                  مقایسهٔ پلن‌ها
                </Button>
              </div>
            </div>
          </div>
        </section>
      </main>

      <PublicFooter />
    </div>
  );
}
