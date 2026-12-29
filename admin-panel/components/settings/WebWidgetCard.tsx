"use client";

import { useEffect, useState } from "react";
import { toast } from "sonner";
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import { Button, buttonVariants } from "@/components/ui/button";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Separator } from "@/components/ui/separator";
import TagInput from "@/components/settings/shared/TagInput";
import { Copy, ExternalLink, Loader2, RotateCcw } from "lucide-react";

type WebChannel = {
  is_active: boolean;
  allowed_origins: string[];
  public_base_url: string;
};

/** FastAPI returns `detail` either as a string or as a list of validation-error objects;
 * rendering the list directly in a toast crashes React, so normalize to plain text. */
function errorText(detail: unknown, fallback: string): string {
  if (typeof detail === "string" && detail.trim()) return detail;
  if (Array.isArray(detail)) {
    const messages = detail
      .map((item) => {
        if (item && typeof item === "object" && "msg" in item) {
          return String((item as { msg: unknown }).msg);
        }
        return "";
      })
      .map((message) => message.replace(/^Value error,\s*/, ""))
      .filter(Boolean);
    if (messages.length > 0) return messages.join("؛ ");
  }
  return fallback;
}

function escapeAttribute(value: string): string {
  return value.replace(/&/g, "&amp;").replace(/"/g, "&quot;").replace(/</g, "&lt;");
}

async function fetchChannel(): Promise<WebChannel> {
  const res = await fetch("/api/proxy/shop/channels/web");
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    throw new Error(errorText(data?.detail, "دریافت تنظیمات ویجت ناموفق بود"));
  }
  return data as WebChannel;
}

function loadErrorMessage(err: unknown): string {
  return err instanceof Error && err.message
    ? err.message
    : "دریافت تنظیمات ویجت ناموفق بود؛ اتصال به سرور را بررسی کنید";
}

export default function WebWidgetCard({ slug }: { slug: string }) {
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);
  const [isActive, setIsActive] = useState(true);
  const [origins, setOrigins] = useState<string[]>([]);
  const [pendingOrigin, setPendingOrigin] = useState("");
  const [publicBaseUrl, setPublicBaseUrl] = useState("");

  const embedUrl = `${publicBaseUrl}/embed/${encodeURIComponent(slug)}`;
  const snippet = `<script src="${publicBaseUrl}/widget.js" data-shop="${escapeAttribute(slug)}"></script>`;

  useEffect(() => {
    let cancelled = false;
    fetchChannel()
      .then((channel) => {
        if (cancelled) return;
        setIsActive(channel.is_active);
        setOrigins(channel.allowed_origins);
        setPublicBaseUrl(channel.public_base_url);
        setLoadError(null);
      })
      .catch((err: unknown) => {
        if (!cancelled) setLoadError(loadErrorMessage(err));
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function retryLoad() {
    setLoading(true);
    setLoadError(null);
    try {
      const channel = await fetchChannel();
      setIsActive(channel.is_active);
      setOrigins(channel.allowed_origins);
      setPublicBaseUrl(channel.public_base_url);
    } catch (err) {
      setLoadError(loadErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }

  async function save() {
    if (loadError) return;
    const pending = pendingOrigin.trim();
    const finalOrigins =
      pending && !origins.includes(pending) ? [...origins, pending] : origins;
    setSaving(true);
    try {
      const res = await fetch("/api/proxy/shop/channels/web", {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ is_active: isActive, allowed_origins: finalOrigins }),
      });
      const data = await res.json().catch(() => null);
      if (!res.ok) {
        toast.error(errorText(data?.detail, "ذخیره تنظیمات ویجت ناموفق بود"));
        return;
      }
      const channel = data as WebChannel;
      setIsActive(channel.is_active);
      setOrigins(channel.allowed_origins);
      setPublicBaseUrl(channel.public_base_url);
      setPendingOrigin("");
      toast.success("تنظیمات ویجت ذخیره شد");
    } catch {
      toast.error("ارتباط با سرور برقرار نشد؛ دوباره تلاش کنید");
    } finally {
      setSaving(false);
    }
  }

  async function copySnippet() {
    try {
      if (navigator.clipboard?.writeText) {
        await navigator.clipboard.writeText(snippet);
        toast.success("کد ویجت کپی شد");
        return;
      }
      throw new Error("clipboard unavailable");
    } catch {
      // Fall through to the legacy textarea copy below (non-secure contexts / denied permission).
    }
    try {
      const area = document.createElement("textarea");
      area.value = snippet;
      area.setAttribute("readonly", "");
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.select();
      const copied = document.execCommand("copy");
      area.remove();
      if (copied) {
        toast.success("کد ویجت کپی شد");
      } else {
        toast.error("کپی ناموفق بود؛ کد را دستی انتخاب کنید");
      }
    } catch {
      toast.error("کپی ناموفق بود؛ کد را دستی انتخاب کنید");
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight">ویجت سایت</h2>
        <p className="text-sm text-muted-foreground">
          دستیار فروش را روی سایت فروشگاه خودتان نمایش دهید؛ مشتریان بدون تلگرام هم می‌توانند گفتگو کنند.
        </p>
      </div>

      <Card>
        <CardHeader>
          <CardTitle>فعال‌سازی و دسترسی</CardTitle>
          <CardDescription>
            فقط دامنه‌هایی که اینجا ثبت می‌شوند اجازه دارند ویجت را روی سایت خود بارگذاری کنند. تا
            وقتی لیست خالی است، ویجت فقط در «پیش‌نمایش» مستقیم باز می‌شود و روی سایت‌ها بارگذاری نمی‌شود.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          {loading ? (
            <div className="flex justify-center py-6">
              <Loader2 className="size-5 animate-spin" />
            </div>
          ) : loadError ? (
            <div className="space-y-3 rounded-lg border border-destructive/40 bg-destructive/5 p-4 text-sm">
              <p className="text-destructive">{loadError}</p>
              <p className="text-xs text-muted-foreground">
                برای جلوگیری از بازنویسی تنظیمات قبلی، فرم تا دریافت موفق تنظیمات نمایش داده نمی‌شود.
              </p>
              <Button type="button" variant="outline" size="sm" onClick={retryLoad}>
                <RotateCcw className="size-3.5" />
                تلاش دوباره
              </Button>
            </div>
          ) : (
            <>
              <div className="flex items-center justify-between gap-3 rounded-lg border p-3">
                <div className="space-y-0.5">
                  <p id="widget-active-label" className="text-sm font-medium">
                    ویجت سایت فعال باشد
                  </p>
                  <p className="text-xs text-muted-foreground">
                    با غیرفعال کردن، ویجت و صفحه گفتگو برای مشتریان در دسترس نخواهد بود.
                  </p>
                </div>
                <Switch
                  aria-labelledby="widget-active-label"
                  checked={isActive}
                  onCheckedChange={setIsActive}
                />
              </div>

              <div className="space-y-2">
                <Label htmlFor="widget-origins">دامنه‌های مجاز</Label>
                <TagInput
                  inputId="widget-origins"
                  ariaLabel="دامنه‌های مجاز"
                  value={origins}
                  onChange={setOrigins}
                  onDraftChange={setPendingOrigin}
                  placeholder="https://example.com"
                />
                <p className="text-xs text-muted-foreground">
                  آدرس را با http یا https وارد کنید و Enter بزنید؛ بدون مسیر یا علامت سوال. برای
                  دامنه اصلی و www هر دو را جداگانه اضافه کنید.
                </p>
              </div>

              <Button onClick={() => void save()} disabled={saving}>
                {saving && <Loader2 className="animate-spin" />}
                {saving ? "در حال ذخیره..." : "ذخیره تنظیمات"}
              </Button>
            </>
          )}
        </CardContent>
      </Card>

      {!loading && !loadError && publicBaseUrl && (
        <Card>
          <CardHeader>
            <CardTitle>نصب روی سایت</CardTitle>
            <CardDescription>
              کد زیر را قبل از بسته شدن تگ <code>body</code> در قالب سایت قرار دهید.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex items-start gap-2 rounded-lg border bg-muted/50 p-3">
              <code className="flex-1 text-xs leading-relaxed break-all" dir="ltr">
                {snippet}
              </code>
              <Button
                type="button"
                variant="outline"
                size="icon-sm"
                onClick={() => void copySnippet()}
                aria-label="کپی کد ویجت"
              >
                <Copy className="size-3.5" />
              </Button>
            </div>
            <Separator />
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-xs text-muted-foreground">
                می‌خواهید قبل از نصب، ظاهر گفتگو را ببینید؟
              </p>
              <a
                href={embedUrl}
                target="_blank"
                rel="noreferrer"
                className={buttonVariants({ variant: "outline", size: "sm" })}
              >
                <ExternalLink className="size-3.5" />
                پیش‌نمایش ویجت
              </a>
            </div>
          </CardContent>
        </Card>
      )}
    </div>
  );
}
