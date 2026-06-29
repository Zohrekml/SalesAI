import { apiFetch } from "@/lib/api";
import { getSessionToken } from "@/lib/session";
import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Badge } from "@/components/ui/badge";
import { Eye, HelpCircle, MousePointerClick } from "lucide-react";

type Summary = {
  event_counts: Record<string, number>;
  products: { product_id: number; title: string; views: number; purchase_clicks: number }[];
  recent_conversations: {
    id: number;
    mode: string;
    telegram_user_id: number;
    created_at: string;
    message_count: number;
  }[];
};

export default async function DashboardPage() {
  const token = await getSessionToken();
  const res = await apiFetch("/api/reports/summary", token);
  const summary: Summary = res.ok
    ? await res.json()
    : { event_counts: {}, products: [], recent_conversations: [] };
  const eventCounts = summary.event_counts ?? {};

  const cards = [
    { label: "بازدید محصول", value: eventCounts.product_view ?? 0, icon: Eye },
    { label: "سوال متداول پرسیده‌شده", value: eventCounts.faq_asked ?? 0, icon: HelpCircle },
    {
      label: "کلیک روی لینک خرید",
      value: eventCounts.purchase_click ?? 0,
      icon: MousePointerClick,
    },
  ];

  return (
    <div className="space-y-8">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">داشبورد گزارش</h1>
        <p className="text-sm text-muted-foreground">عملکرد دستیار فروش در یک نگاه</p>
      </div>

      <div className="grid grid-cols-2 gap-4 md:grid-cols-3">
        {cards.map((c) => (
          <Card key={c.label}>
            <CardHeader className="flex flex-row items-center justify-between pb-2">
              <CardTitle className="text-sm font-medium text-muted-foreground">
                {c.label}
              </CardTitle>
              <c.icon className="size-4 text-muted-foreground" />
            </CardHeader>
            <CardContent>
              <p className="text-2xl font-bold">{c.value}</p>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>عملکرد محصولات</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>محصول</TableHead>
                <TableHead>بازدید</TableHead>
                <TableHead>کلیک خرید</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {summary.products.map((p) => (
                <TableRow key={p.product_id}>
                  <TableCell className="font-medium">{p.title}</TableCell>
                  <TableCell>{p.views}</TableCell>
                  <TableCell>{p.purchase_clicks}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>گفتگوهای اخیر</CardTitle>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>شناسه کاربر تلگرام</TableHead>
                <TableHead>حالت</TableHead>
                <TableHead>تعداد پیام</TableHead>
                <TableHead>تاریخ</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {summary.recent_conversations.map((c) => (
                <TableRow key={c.id}>
                  <TableCell>{c.telegram_user_id}</TableCell>
                  <TableCell>
                    <Badge variant={c.mode === "sales" ? "default" : "secondary"}>
                      {c.mode === "sales" ? "فروش" : "مشاوره"}
                    </Badge>
                  </TableCell>
                  <TableCell>{c.message_count}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {new Date(c.created_at).toLocaleString("fa-IR")}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
