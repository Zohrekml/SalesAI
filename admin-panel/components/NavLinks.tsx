"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { FlaskConical, LayoutDashboard, Package, Rocket, Settings, Sparkles } from "lucide-react";

const LINKS = [
  { href: "/dashboard", label: "داشبورد", icon: LayoutDashboard },
  { href: "/onboarding", label: "راه‌اندازی", icon: Rocket },
  { href: "/products", label: "محصولات", icon: Package },
  { href: "/playground", label: "آزمایشگاه", icon: FlaskConical },
  { href: "/settings", label: "تنظیمات بات", icon: Settings },
  { href: "/pricing", label: "تعرفه‌ها و ارتقا", icon: Sparkles },
];

export default function NavLinks({ onNavigate }: { onNavigate?: () => void }) {
  const pathname = usePathname();

  return (
    <nav className="flex flex-1 flex-col gap-1">
      {LINKS.map(({ href, label, icon: Icon }) => {
        const active = pathname === href;
        return (
          <Link
            key={href}
            href={href}
            onClick={onNavigate}
            className={cn(
              "flex items-center gap-2 rounded-md px-3 py-2 text-sm font-medium transition-colors",
              active
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:bg-accent hover:text-accent-foreground"
            )}
          >
            <Icon className="size-4" />
            {label}
          </Link>
        );
      })}
    </nav>
  );
}
