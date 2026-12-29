import Link from "next/link";
import { Bot } from "lucide-react";

export default function PublicFooter() {
  return (
    <footer className="border-t bg-muted/30">
      <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-4 py-8 text-sm text-muted-foreground md:flex-row">
        <div className="flex items-center gap-2">
          <span className="flex size-8 items-center justify-center rounded-lg bg-primary text-primary-foreground">
            <Bot className="size-4" />
          </span>
          <span>دستیار فروش هوشمند — پاسخ‌گویی خودکار فارسی برای فروشگاه‌ها</span>
        </div>
        <nav className="flex items-center gap-5">
          <Link href="/pricing" className="hover:text-foreground">
            تعرفه‌ها
          </Link>
          <Link href="/login" className="hover:text-foreground">
            ورود فروشگاه‌داران
          </Link>
          <Link href="/platform/login" className="hover:text-foreground">
            مدیریت پلتفرم
          </Link>
        </nav>
      </div>
    </footer>
  );
}
