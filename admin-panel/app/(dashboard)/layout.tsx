import { redirect } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { getSessionToken } from "@/lib/session";
import NavLinks from "@/components/NavLinks";
import LogoutButton from "@/components/LogoutButton";
import MobileNav from "@/components/MobileNav";
import { Separator } from "@/components/ui/separator";
import { Store } from "lucide-react";

export default async function DashboardLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const token = await getSessionToken();
  if (!token) redirect("/login");

  const res = await apiFetch("/api/me", token);
  if (!res.ok) redirect("/login");
  const shop = await res.json();

  return (
    <div className="flex min-h-screen flex-col bg-muted/30 md:flex-row">
      <MobileNav shop={{ name: shop.name, owner_email: shop.owner_email }} />
      <aside className="hidden w-64 shrink-0 flex-col border-l bg-background p-4 md:flex">
        <div className="mb-4 flex items-center gap-2 px-2 py-1">
          <div className="flex size-9 items-center justify-center rounded-md bg-primary/10 text-primary">
            <Store className="size-5" />
          </div>
          <div className="min-w-0">
            <p className="truncate text-sm font-semibold">{shop.name}</p>
            <p className="truncate text-xs text-muted-foreground">{shop.owner_email}</p>
          </div>
        </div>
        <Separator className="mb-4" />
        <NavLinks />
        <Separator className="my-4" />
        <LogoutButton />
      </aside>
      <main className="flex-1 overflow-x-hidden p-4 md:p-8">
        <div className="mx-auto max-w-5xl">{children}</div>
      </main>
    </div>
  );
}
