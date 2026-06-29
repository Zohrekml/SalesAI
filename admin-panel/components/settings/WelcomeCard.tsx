"use client";

import { useState } from "react";
import { AccordionItem, AccordionTrigger, AccordionContent } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import { Input } from "@/components/ui/input";
import { Textarea } from "@/components/ui/textarea";
import { Switch } from "@/components/ui/switch";
import { Button } from "@/components/ui/button";
import { Plus, Trash2 } from "lucide-react";

export default function WelcomeCard({
  welcomeMessage,
  onWelcomeMessageChange,
  smartEngagementEnabled,
  onSmartEngagementEnabledChange,
  starterMessages,
  onStarterMessagesChange,
}: {
  welcomeMessage: string;
  onWelcomeMessageChange: (v: string) => void;
  smartEngagementEnabled: boolean;
  onSmartEngagementEnabledChange: (v: boolean) => void;
  starterMessages: string[];
  onStarterMessagesChange: (v: string[]) => void;
}) {
  const [editingIndex, setEditingIndex] = useState<number | null>(null);
  const complete = Boolean(welcomeMessage);

  function updateMessage(index: number, value: string) {
    onStarterMessagesChange(starterMessages.map((m, i) => (i === index ? value : m)));
  }

  function removeMessage(index: number) {
    onStarterMessagesChange(starterMessages.filter((_, i) => i !== index));
  }

  function addMessage() {
    onStarterMessagesChange([...starterMessages, "سوال جدید"]);
    setEditingIndex(starterMessages.length);
  }

  return (
    <AccordionItem
      value="welcome"
      className="not-last:border-b-0 rounded-xl border bg-card px-4 ring-1 ring-foreground/10"
    >
      <AccordionTrigger className="hover:no-underline">
        <div className="flex flex-1 items-center justify-between gap-2 pl-2">
          <div>
            <p className="font-medium">اطلاعات صفحه خوش‌آمدگویی</p>
            <p className="text-xs font-normal text-muted-foreground">
              فقط وقتی گفتگو با حالت مشاوره شروع می‌شود استفاده می‌شود، نه در حالت خرید مستقیم محصول
            </p>
          </div>
          <Badge variant={complete ? "secondary" : "outline"}>
            {complete ? "تکمیل شده" : "تکمیل نشده"}
          </Badge>
        </div>
      </AccordionTrigger>
      <AccordionContent className="space-y-4 pt-2">
        <div className="space-y-2">
          <Label htmlFor="welcome-message">پیام خوش‌آمدگویی</Label>
          <Textarea
            id="welcome-message"
            rows={3}
            value={welcomeMessage}
            onChange={(e) => onWelcomeMessageChange(e.target.value)}
          />
        </div>

        <div className="flex items-center justify-between gap-3 rounded-lg border p-3">
          <div className="space-y-0.5">
            <p className="text-sm font-medium">تعامل هوشمند</p>
            <p className="text-xs text-muted-foreground">
              وقتی کاربر مردد است، یک پیام پیشنهادی هوشمند و دکمه‌های پیشنهاد گفتگو نشان داده می‌شود.
            </p>
          </div>
          <Switch checked={smartEngagementEnabled} onCheckedChange={onSmartEngagementEnabledChange} />
        </div>

        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <Label>پیام‌های پیشنهادی آغازین</Label>
            <Button type="button" variant="outline" size="sm" className="gap-1" onClick={addMessage}>
              <Plus className="size-3" />
              افزودن سوال
            </Button>
          </div>
          <div className="space-y-2">
            {starterMessages.map((message, index) => (
              <div key={index} className="flex items-center gap-2">
                {editingIndex === index ? (
                  <Input
                    autoFocus
                    value={message}
                    onChange={(e) => updateMessage(index, e.target.value)}
                    onBlur={() => setEditingIndex(null)}
                    onKeyDown={(e) => e.key === "Enter" && setEditingIndex(null)}
                  />
                ) : (
                  <p className="flex-1 truncate rounded-lg border border-transparent px-2.5 py-1 text-sm">
                    {message}
                  </p>
                )}
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => setEditingIndex(editingIndex === index ? null : index)}
                >
                  ویرایش
                </Button>
                <Button
                  type="button"
                  variant="ghost"
                  size="icon"
                  onClick={() => removeMessage(index)}
                  className="text-destructive hover:text-destructive"
                >
                  <Trash2 className="size-4" />
                </Button>
              </div>
            ))}
            {starterMessages.length === 0 && (
              <p className="text-sm text-muted-foreground">هنوز پیامی اضافه نشده است.</p>
            )}
          </div>
        </div>
      </AccordionContent>
    </AccordionItem>
  );
}
