"use client";

import { useState } from "react";
import { toast } from "sonner";
import { ExternalLink, Loader2, Phone, Save, UserRound } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { cn } from "@/lib/utils";
import {
  LEAD_STATUSES,
  LEAD_STATUS_LABELS,
  fa,
  formatDateTime,
  leadStatusClass,
  platformFetch,
  responseError,
  toman,
  type PlatformLead,
} from "@/components/platform/types";

function LeadCard({
  lead,
  planName,
  onChanged,
}: {
  lead: PlatformLead;
  planName: string;
  onChanged: () => void;
}) {
  const [status, setStatus] = useState(lead.status);
  const [note, setNote] = useState(lead.admin_note);
  const [saving, setSaving] = useState(false);
  const dirty = status !== lead.status || note !== lead.admin_note;

  async function save() {
    setSaving(true);
    const res = await platformFetch(`/leads/${lead.id}`, {
      method: "PATCH",
      body: JSON.stringify({ status, admin_note: note }),
    });
    setSaving(false);
    if (!res.ok) {
      toast.error(await responseError(res, "ذخیرهٔ درخواست ناموفق بود"));
      return;
    }
    toast.success("درخواست به‌روزرسانی شد");
    onChanged();
  }

  return (
    <Card>
      <CardContent className="space-y-4 pt-6">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div className="flex items-start gap-3">
            <span className="flex size-10 shrink-0 items-center justify-center rounded-full bg-primary/10 text-primary">
              <UserRound className="size-5" />
            </span>
            <div className="space-y-1">
              <div className="flex flex-wrap items-center gap-2">
                <p className="font-semibold">{lead.full_name}</p>
                <span
                  className={cn(
                    "inline-flex h-5 items-center rounded-full border px-2 text-xs font-medium",
                    leadStatusClass(lead.status)
                  )}
                >
                  {LEAD_STATUS_LABELS[lead.status] ?? lead.status}
                </span>
              </div>
              <p className="text-sm text-muted-foreground">
                فروشگاه: <span className="text-foreground">{lead.shop_name}</span>
              </p>
              <div className="flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-muted-foreground">
                <a
                  href={`tel:${lead.mobile}`}
                  dir="ltr"
                  className="inline-flex items-center gap-1 font-medium text-primary hover:underline"
                >
                  <Phone className="size-3.5" />
                  {lead.mobile}
                </a>
                {lead.shop_url && (
                  <a
                    href={lead.shop_url}
                    target="_blank"
                    rel="noreferrer"
                    dir="ltr"
                    className="inline-flex items-center gap-1 text-primary hover:underline"
                  >
                    <ExternalLink className="size-3.5" />
                    {lead.shop_url}
                  </a>
                )}
                <span>{formatDateTime(lead.created_at)}</span>
              </div>
            </div>
          </div>
          <div className="rounded-xl border bg-muted/40 px-3 py-2 text-xs leading-6">
            <p>
              پلن: <span className="font-medium text-foreground">{planName}</span> ·{" "}
              {fa(lead.months)} ماهه
            </p>
            <p>
              مبلغ استعلام: <span className="font-medium text-foreground">{toman(lead.quoted_price_toman)}</span>
            </p>
          </div>
        </div>

        {lead.message && (
          <p className="rounded-lg bg-muted/50 px-3 py-2 text-sm leading-7 text-muted-foreground">
            «{lead.message}»
          </p>
        )}

        <div className="grid gap-3 border-t pt-4 md:grid-cols-[200px_1fr_auto] md:items-end">
          <div className="space-y-2">
            <Label>وضعیت پیگیری</Label>
            <Select
              value={status}
              onValueChange={(value) => {
                if (typeof value === "string") setStatus(value);
              }}
            >
              <SelectTrigger className="w-full">
                <SelectValue placeholder="انتخاب وضعیت">
                  {(value: string | null) =>
                    LEAD_STATUS_LABELS[value ?? ""] ?? "انتخاب وضعیت"
                  }
                </SelectValue>
              </SelectTrigger>
              <SelectContent>
                {LEAD_STATUSES.map((s) => (
                  <SelectItem key={s} value={s}>
                    {LEAD_STATUS_LABELS[s]}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="space-y-2">
            <Label htmlFor={`lead-note-${lead.id}`}>یادداشت ادمین</Label>
            <Textarea
              id={`lead-note-${lead.id}`}
              rows={2}
              placeholder="نتیجهٔ تماس، تاریخ پیگیری بعدی، ..."
              value={note}
              onChange={(e) => setNote(e.target.value)}
            />
          </div>
          <Button onClick={save} disabled={saving || !dirty}>
            {saving ? <Loader2 className="animate-spin" /> : <Save />}
            ذخیره
          </Button>
        </div>
      </CardContent>
    </Card>
  );
}

export default function LeadsPanel({
  leads,
  planNames,
  onChanged,
}: {
  leads: PlatformLead[];
  planNames: Record<string, string>;
  onChanged: () => void;
}) {
  const [filter, setFilter] = useState<string>("all");

  const counts: Record<string, number> = { all: leads.length };
  for (const status of LEAD_STATUSES) {
    counts[status] = leads.filter((l) => l.status === status).length;
  }
  const visible =
    filter === "all" ? leads : leads.filter((l) => l.status === filter);

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-2">
        {(["all", ...LEAD_STATUSES] as const).map((key) => (
          <button
            key={key}
            type="button"
            onClick={() => setFilter(key)}
            className={cn(
              "rounded-full border px-3 py-1.5 text-xs font-medium transition-colors",
              filter === key
                ? "border-primary bg-primary text-primary-foreground"
                : "bg-background text-muted-foreground hover:text-foreground"
            )}
          >
            {key === "all" ? "همه" : LEAD_STATUS_LABELS[key]} ({fa(counts[key] ?? 0)})
          </button>
        ))}
      </div>

      {visible.length === 0 ? (
        <Card>
          <CardContent className="py-12 text-center text-sm text-muted-foreground">
            {leads.length === 0
              ? "هنوز درخواستی از صفحهٔ تعرفه‌ها ثبت نشده است."
              : "در این وضعیت درخواستی وجود ندارد."}
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {visible.map((lead) => (
            <LeadCard
              key={`${lead.id}-${lead.status}`}
              lead={lead}
              planName={planNames[lead.plan_key] ?? lead.plan_key}
              onChanged={onChanged}
            />
          ))}
        </div>
      )}
    </div>
  );
}
