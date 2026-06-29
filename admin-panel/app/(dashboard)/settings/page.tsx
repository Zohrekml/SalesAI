import { apiFetch } from "@/lib/api";
import { getSessionToken } from "@/lib/session";
import SettingsTabs from "@/components/settings/SettingsTabs";

export default async function SettingsPage({
  searchParams,
}: {
  searchParams: Promise<{ tab?: string }>;
}) {
  const { tab } = await searchParams;
  const token = await getSessionToken();

  const [shopRes, faqsRes, conversationsRes] = await Promise.all([
    apiFetch("/api/me", token),
    apiFetch("/api/faqs", token),
    apiFetch("/api/conversations", token),
  ]);

  const shop = await shopRes.json();
  const faqs = await faqsRes.json();
  const conversations = await conversationsRes.json();

  return (
    <SettingsTabs
      defaultTab={tab}
      shop={shop}
      faqs={faqs}
      conversations={conversations}
    />
  );
}
