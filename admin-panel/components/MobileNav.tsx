"use client";

import { useState } from "react";
import { Menu, Store } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Separator } from "@/components/ui/separator";
import { Sheet, SheetContent, SheetTrigger } from "@/components/ui/sheet";
import NavLinks from "@/components/NavLinks";
import LogoutButton from "@/components/LogoutButton";

export default function MobileNav({
  shop,
}: {
  shop: { name: string; owner_email: string };
}) {
  const [open, setOpen] = useState(false);

  return (
    <header className="sticky top-0 z-40 flex items-center justify-between border-b bg-background p-3 md:hidden">
      <div className="flex min-w-0 items-center gap-2">
        <div className="flex size-8 shrink-0 items-center justify-center rounded-md bg-primary/10 text-primary">
          <Store className="size-4" />
        </div>
        <p className="truncate text-sm font-semibold">{shop.name}</p>
      </div>

      <Sheet open={open} onOpenChange={setOpen}>
        <SheetTrigger render={<Button variant="ghost" size="icon" />}>
          <Menu className="size-5" />
          <span className="sr-only">باز کردن منو</span>
        </SheetTrigger>
        <SheetContent>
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
          <NavLinks onNavigate={() => setOpen(false)} />
          <Separator className="my-4" />
          <LogoutButton />
        </SheetContent>
      </Sheet>
    </header>
  );
}
