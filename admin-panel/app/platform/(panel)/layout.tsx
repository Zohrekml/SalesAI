import { redirect } from "next/navigation";
import Link from "next/link";
import { ShieldCheck } from "lucide-react";
import { apiFetch } from "@/lib/api";
import { getPlatformToken } from "@/lib/session";
import PlatformLogoutButton from "@/components/platform/PlatformLogoutButton";
import { Badge } from "@/components/ui/badge";

export default async function PlatformPanelLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const token = await getPlatformToken();
  if (!token) redirect("/platform/login");

  const res = await apiFetch("/api/platform/me", token);
  if (!res.ok) redirect("/platform/login");
  const admin: { id: number; username: string } = await res.json();

  return (
    <div className="min-h-screen bg-muted/30">
      <header className="sticky top-0 z-30 border-b bg-background">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-4 px-4 py-3">
          <div className="flex items-center gap-2.5">
            <span className="flex size-9 items-center justify-center rounded-lg bg-primary text-primary-foreground">
              <ShieldCheck className="size-5" />
            </span>
            <div>
              <p className="text-sm font-bold leading-tight">پنل مدیریت پلتفرم</p>
              <p className="text-xs text-muted-foreground">فروشگاه‌ها، اشتراک‌ها و درخواست‌ها</p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <Badge variant="secondary" className="hidden sm:inline-flex">
              {admin.username}
            </Badge>
            <Link
              href="/"
              className="px-2 text-sm text-muted-foreground underline-offset-4 hover:text-foreground hover:underline"
            >
              سایت اصلی
            </Link>
            <PlatformLogoutButton />
          </div>
        </div>
      </header>
      <main className="mx-auto max-w-7xl px-4 py-8">{children}</main>
    </div>
  );
}
