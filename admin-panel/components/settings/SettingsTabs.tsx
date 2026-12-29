"use client";

import { Tabs, TabsList, TabsTrigger, TabsContent } from "@/components/ui/tabs";
import { Settings, HelpCircle, ClipboardList, MessageSquare, Globe } from "lucide-react";
import GeneralTab from "@/components/settings/GeneralTab";
import FaqsTab from "@/components/settings/FaqsTab";
import InstructionsTab from "@/components/settings/InstructionsTab";
import ChatTab from "@/components/settings/ChatTab";
import WebWidgetCard from "@/components/settings/WebWidgetCard";
import type { Shop, Faq, ConversationSummary } from "@/components/settings/types";

const TABS = [
  { value: "general", label: "عمومی", icon: Settings },
  { value: "faqs", label: "سوالات متداول", icon: HelpCircle },
  { value: "instructions", label: "دستورالعمل‌ها", icon: ClipboardList },
  { value: "widget", label: "ویجت سایت", icon: Globe },
  { value: "chat", label: "چت", icon: MessageSquare },
];

export default function SettingsTabs({
  defaultTab,
  shop,
  faqs,
  conversations,
}: {
  defaultTab?: string;
  shop: Shop;
  faqs: Faq[];
  conversations: ConversationSummary[];
}) {
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight">تنظیمات بات</h1>
        <p className="text-sm text-muted-foreground">
          همه‌ی تنظیمات دستیار فروش هوشمند را از این صفحه مدیریت کنید
        </p>
      </div>

      <Tabs defaultValue={defaultTab && TABS.some((t) => t.value === defaultTab) ? defaultTab : "general"}>
        <TabsList className="h-auto flex-wrap">
          {TABS.map(({ value, label, icon: Icon }) => (
            <TabsTrigger key={value} value={value} className="gap-1.5">
              <Icon className="size-4" />
              {label}
            </TabsTrigger>
          ))}
        </TabsList>

        <TabsContent value="general" className="mt-6">
          <GeneralTab shop={shop} />
        </TabsContent>
        <TabsContent value="faqs" className="mt-6">
          <FaqsTab initialFaqs={faqs} />
        </TabsContent>
        <TabsContent value="instructions" className="mt-6">
          <InstructionsTab shop={shop} />
        </TabsContent>
        <TabsContent value="widget" className="mt-6">
          <WebWidgetCard slug={shop.slug} />
        </TabsContent>
        <TabsContent value="chat" className="mt-6">
          <ChatTab initialConversations={conversations} />
        </TabsContent>
      </Tabs>
    </div>
  );
}
