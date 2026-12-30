import { redirect } from "next/navigation";
import { apiFetch } from "@/lib/api";
import { getSessionToken } from "@/lib/session";
import OnboardingWizard from "@/components/onboarding/OnboardingWizard";

export const dynamic = "force-dynamic";

export default async function OnboardingPage() {
  const token = await getSessionToken();
  if (!token) redirect("/login");

  const [meRes, productsRes, faqsRes, telegramRes, webRes] = await Promise.all([
    apiFetch("/api/me", token),
    apiFetch("/api/products", token),
    apiFetch("/api/faqs", token),
    apiFetch("/api/shop/channels/telegram", token),
    apiFetch("/api/shop/channels/web", token),
  ]);

  if (!meRes.ok) redirect("/login");

  const shop = await meRes.json();
  const products = productsRes.ok ? await productsRes.json() : [];
  const faqs = faqsRes.ok ? await faqsRes.json() : [];
  const telegram = telegramRes.ok ? await telegramRes.json() : null;
  const webChannel = webRes.ok ? await webRes.json() : null;

  return (
    <OnboardingWizard
      shop={shop}
      initialProducts={products}
      initialFaqs={faqs}
      telegram={telegram}
      webChannel={webChannel}
    />
  );
}
