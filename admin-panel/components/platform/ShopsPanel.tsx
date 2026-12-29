"use client";

import { useState } from "react";
import { toast } from "sonner";
import { CalendarClock, RefreshCw, XCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import {
  fa,
  formatDate,
  platformFetch,
  responseError,
  toman,
  type PlatformShop,
} from "@/components/platform/types";

export default function ShopsPanel({
  shops,
  onActivate,
  onChanged,
}: {
  shops: PlatformShop[];
  onActivate: (shop: PlatformShop) => void;
  onChanged: () => void;
}) {
  const [cancellingId, setCancellingId] = useState<number | null>(null);

  async function cancelSubscription(shop: PlatformShop) {
    const sub = shop.subscription;
    if (!sub) return;
    if (
      !confirm(
        `اشتراک «${sub.plan_name}» فروشگاه «${shop.name}» لغو شود؟ پس از لغو، فروشگاه به پلن رایگان برمی‌گردد.`
      )
    ) {
      return;
    }
    setCancellingId(sub.id);
    const res = await platformFetch(`/subscriptions/${sub.id}/cancel`, { method: "POST" });
    setCancellingId(null);
    if (!res.ok) {
      toast.error(await responseError(res, "لغو اشتراک ناموفق بود"));
      return;
    }
    toast.success("اشتراک لغو شد");
    onChanged();
  }

  return (
    <Card>
      <CardContent className="pt-6">
        <div className="overflow-x-auto">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>فروشگاه</TableHead>
                <TableHead>پلن فعلی</TableHead>
                <TableHead>اشتراک فعال</TableHead>
                <TableHead>مصرف این ماه</TableHead>
                <TableHead>محصولات / FAQ</TableHead>
                <TableHead>عملیات</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {shops.map((shop) => (
                <TableRow key={shop.id}>
                  <TableCell>
                    <p className="font-medium">{shop.name}</p>
                    <p className="text-xs text-muted-foreground" dir="ltr">
                      {shop.slug}
                    </p>
                    <p className="text-xs text-muted-foreground" dir="ltr">
                      {shop.owner_email ?? "—"}
                    </p>
                  </TableCell>
                  <TableCell>
                    <Badge variant={shop.subscription ? "default" : "secondary"}>
                      {shop.effective_plan_label}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    {shop.subscription ? (
                      <div className="space-y-0.5 text-xs">
                        <p className="font-medium text-foreground">
                          {shop.subscription.plan_name} · {fa(shop.subscription.months)} ماهه
                        </p>
                        <p className="text-muted-foreground">
                          تا {formatDate(shop.subscription.ends_at)}
                        </p>
                        <p className="text-muted-foreground">
                          مبلغ: {toman(shop.subscription.price_toman)}
                        </p>
                      </div>
                    ) : (
                      <span className="text-xs text-muted-foreground">اشتراک فعال ندارد</span>
                    )}
                  </TableCell>
                  <TableCell>
                    <div className="space-y-0.5 text-xs">
                      <p>{fa(shop.month_turns)} گفتگو</p>
                      <p className="text-muted-foreground">هزینه: {toman(shop.month_cost_toman)}</p>
                    </div>
                  </TableCell>
                  <TableCell>
                    <span className="text-sm">
                      {fa(shop.products_count)} / {fa(shop.faqs_count)}
                    </span>
                  </TableCell>
                  <TableCell>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Button size="sm" onClick={() => onActivate(shop)}>
                        <CalendarClock className="size-3.5" />
                        {shop.subscription ? "تمدید / تغییر" : "فعال‌سازی اشتراک"}
                      </Button>
                      {shop.subscription && (
                        <Button
                          size="sm"
                          variant="destructive"
                          disabled={cancellingId === shop.subscription.id}
                          onClick={() => cancelSubscription(shop)}
                        >
                          <XCircle className="size-3.5" />
                          لغو
                        </Button>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
              {shops.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="py-8 text-center text-muted-foreground">
                    هنوز فروشگاهی ثبت نشده است.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </div>
        <p className="mt-4 flex items-center gap-1.5 text-xs text-muted-foreground">
          <RefreshCw className="size-3.5" />
          فروشگاه‌هایی که اشتراک فعال ندارند با پلن رایگان (یا پلن قدیمی خودشان) کار می‌کنند.
        </p>
      </CardContent>
    </Card>
  );
}
