"use client";

import { useState } from "react";
import { Card, CardContent } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { Dialog, DialogContent, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Loader2 } from "lucide-react";
import { cn } from "@/lib/utils";
import type { ConversationSummary, ConversationMessage } from "@/components/settings/types";

function channelLabel(channel: string): string {
  if (channel === "web") return "سایت";
  if (channel === "bale") return "بله";
  return "تلگرام";
}

export default function ChatTab({ initialConversations }: { initialConversations: ConversationSummary[] }) {
  const [openId, setOpenId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ConversationMessage[]>([]);
  const [loading, setLoading] = useState(false);

  async function openConversation(id: number) {
    setOpenId(id);
    setLoading(true);
    const res = await fetch(`/api/proxy/conversations/${id}`);
    setLoading(false);
    if (res.ok) setMessages(await res.json());
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight">تاریخچه چت</h2>
        <p className="text-sm text-muted-foreground">گفتگوهای انجام‌شده با مشتریان از طریق بات</p>
      </div>

      <Card>
        <CardContent className="pt-6">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>مشتری</TableHead>
                <TableHead>کانال</TableHead>
                <TableHead>حالت</TableHead>
                <TableHead>محصول</TableHead>
                <TableHead>تعداد پیام</TableHead>
                <TableHead>تاریخ</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {initialConversations.map((c) => (
                <TableRow
                  key={c.id}
                  className="cursor-pointer"
                  onClick={() => openConversation(c.id)}
                >
                  <TableCell className="font-medium">
                    {c.channel === "web"
                      ? "مشتری سایت"
                      : c.telegram_user_id ?? "—"}
                  </TableCell>
                  <TableCell className="text-muted-foreground">
                    {channelLabel(c.channel)}
                  </TableCell>
                  <TableCell>{c.mode === "sales" ? "فروش" : "مشاوره"}</TableCell>
                  <TableCell className="text-muted-foreground">{c.product_title ?? "—"}</TableCell>
                  <TableCell>{c.message_count.toLocaleString("fa-IR")}</TableCell>
                  <TableCell className="text-muted-foreground">
                    {new Date(c.created_at).toLocaleString("fa-IR")}
                  </TableCell>
                </TableRow>
              ))}
              {initialConversations.length === 0 && (
                <TableRow>
                  <TableCell colSpan={6} className="text-center text-muted-foreground">
                    هنوز مکالمه‌ای ثبت نشده است.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Dialog open={openId !== null} onOpenChange={(open) => !open && setOpenId(null)}>
        <DialogContent className="sm:max-w-md">
          <DialogHeader>
            <DialogTitle>جزئیات مکالمه</DialogTitle>
          </DialogHeader>
          {loading ? (
            <div className="flex justify-center py-6">
              <Loader2 className="size-5 animate-spin" />
            </div>
          ) : (
            <div className="max-h-96 space-y-2 overflow-y-auto">
              {messages.map((m, i) => (
                <div
                  key={i}
                  className={cn(
                    "max-w-[85%] rounded-lg px-3 py-2 text-sm",
                    m.role === "assistant"
                      ? "bg-muted"
                      : "mr-auto bg-primary text-primary-foreground"
                  )}
                >
                  {m.content}
                </div>
              ))}
            </div>
          )}
        </DialogContent>
      </Dialog>
    </div>
  );
}
