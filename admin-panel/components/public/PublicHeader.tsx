import Link from "next/link";
import { Bot } from "lucide-react";
import { Button } from "@/components/ui/button";

export default function PublicHeader() {
  return (
    <header className="sticky top-0 z-40 border-b bg-background/80 backdrop-blur">
      <div className="mx-auto flex h-16 max-w-6xl items-center justify-between gap-4 px-4">
        <Link href="/" className="flex items-center gap-2">
          <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Bot className="size-5" />
          </span>
          <span className="text-base font-bold">دستیار فروش هوشمند</span>
        </Link>

        <nav className="hidden items-center gap-6 text-sm text-muted-foreground md:flex">
          <Link href="/#features" className="transition-colors hover:text-foreground">
            امکانات
          </Link>
          <Link href="/#how-it-works" className="transition-colors hover:text-foreground">
            نحوهٔ کار
          </Link>
          <Link href="/pricing" className="transition-colors hover:text-foreground">
            تعرفه‌ها
          </Link>
        </nav>

        <div className="flex items-center gap-2">
          <Button variant="ghost" size="sm" nativeButton={false} render={<Link href="/login" />}>
            ورود
          </Button>
          <Button size="sm" nativeButton={false} render={<Link href="/register" />}>
            ثبت‌نام رایگان
          </Button>
        </div>
      </div>
    </header>
  );
}
