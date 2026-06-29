"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Loader2 } from "lucide-react";
import type { Faq } from "@/components/settings/types";

function FaqForm({
  editingFaq,
  onOpenChange,
  onSaved,
}: {
  editingFaq: Faq | null;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const [question, setQuestion] = useState(editingFaq?.question ?? "");
  const [answer, setAnswer] = useState(editingFaq?.answer ?? "");
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    const method = editingFaq ? "PATCH" : "POST";
    const url = editingFaq ? `/api/proxy/faqs/${editingFaq.id}` : "/api/proxy/faqs";

    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question, answer }),
    });

    setSaving(false);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      toast.error(data.detail ?? "ذخیره ناموفق بود");
      return;
    }

    toast.success("سوال ذخیره شد");
    onOpenChange(false);
    onSaved();
  }

  return (
    <>
      <DialogHeader>
        <DialogTitle>{editingFaq ? "ویرایش سوال" : "افزودن سوال متداول جدید"}</DialogTitle>
      </DialogHeader>
      <div className="space-y-3">
        <div className="space-y-2">
          <Label>سوال</Label>
          <Input value={question} onChange={(e) => setQuestion(e.target.value)} />
        </div>
        <div className="space-y-2">
          <Label>پاسخ</Label>
          <Textarea rows={3} value={answer} onChange={(e) => setAnswer(e.target.value)} />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={() => onOpenChange(false)}>
          لغو
        </Button>
        <Button onClick={save} disabled={saving || !question.trim() || !answer.trim()}>
          {saving && <Loader2 className="animate-spin" />}
          {saving ? "در حال ذخیره..." : "افزودن"}
        </Button>
      </DialogFooter>
    </>
  );
}

export default function AddFaqDialog({
  open,
  onOpenChange,
  editingFaq,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editingFaq: Faq | null;
  onSaved: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        {open && (
          <FaqForm
            key={editingFaq?.id ?? "new"}
            editingFaq={editingFaq}
            onOpenChange={onOpenChange}
            onSaved={onSaved}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
