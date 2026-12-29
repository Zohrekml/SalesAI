"use client";

import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { LogOut } from "lucide-react";

export default function PlatformLogoutButton() {
  const router = useRouter();

  async function logout() {
    await fetch("/api/platform/logout", { method: "POST" });
    router.push("/platform/login");
    router.refresh();
  }

  return (
    <Button variant="ghost" size="sm" onClick={logout} className="gap-1.5 text-destructive hover:bg-destructive/10 hover:text-destructive">
      <LogOut className="size-4" />
      خروج
    </Button>
  );
}
