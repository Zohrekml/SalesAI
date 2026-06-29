"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Accordion } from "@/components/ui/accordion";
import { Loader2 } from "lucide-react";
import BusinessInfoCard from "@/components/settings/BusinessInfoCard";
import PersonalityCard from "@/components/settings/PersonalityCard";
import WelcomeCard from "@/components/settings/WelcomeCard";
import type { Shop } from "@/components/settings/types";

export default function GeneralTab({ shop }: { shop: Shop }) {
  const router = useRouter();
  const [saving, setSaving] = useState(false);

  const [logoUrl, setLogoUrl] = useState(shop.logo_url ?? "");
  const [name, setName] = useState(shop.name);
  const [description, setDescription] = useState(shop.description);
  const [categories, setCategories] = useState(shop.categories);
  const [supportInfo, setSupportInfo] = useState(shop.support_info);

  const [toneStyle, setToneStyle] = useState(shop.tone_style);

  const [welcomeMessage, setWelcomeMessage] = useState(shop.welcome_message);
  const [smartEngagementEnabled, setSmartEngagementEnabled] = useState(
    shop.smart_engagement_enabled
  );
  const [starterMessages, setStarterMessages] = useState(shop.starter_messages);

  async function save() {
    setSaving(true);
    const res = await fetch("/api/proxy/shop", {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        name,
        logo_url: logoUrl || null,
        description,
        categories,
        support_info: supportInfo,
        tone_style: toneStyle,
        welcome_message: welcomeMessage,
        smart_engagement_enabled: smartEngagementEnabled,
        starter_messages: starterMessages,
      }),
    });

    setSaving(false);
    if (!res.ok) {
      toast.error("ذخیره ناموفق بود");
      return;
    }
    toast.success("تغییرات ذخیره شد");
    router.refresh();
  }

  return (
    <div className="space-y-6">
      <Accordion defaultValue={["business"]} className="space-y-3">
        <BusinessInfoCard
          logoUrl={logoUrl}
          onLogoUrlChange={setLogoUrl}
          name={name}
          onNameChange={setName}
          description={description}
          onDescriptionChange={setDescription}
          categories={categories}
          onCategoriesChange={setCategories}
          supportInfo={supportInfo}
          onSupportInfoChange={setSupportInfo}
        />
        <PersonalityCard toneStyle={toneStyle} onToneStyleChange={setToneStyle} />
        <WelcomeCard
          welcomeMessage={welcomeMessage}
          onWelcomeMessageChange={setWelcomeMessage}
          smartEngagementEnabled={smartEngagementEnabled}
          onSmartEngagementEnabledChange={setSmartEngagementEnabled}
          starterMessages={starterMessages}
          onStarterMessagesChange={setStarterMessages}
        />
      </Accordion>

      <Button onClick={save} disabled={saving}>
        {saving && <Loader2 className="animate-spin" />}
        {saving ? "در حال ذخیره..." : "ذخیره تغییرات"}
      </Button>
    </div>
  );
}
