"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Card, CardContent } from "@/components/ui/card";
import { Search, Upload, Plus, Pencil, Trash2 } from "lucide-react";
import AddFaqDialog from "@/components/settings/AddFaqDialog";
import ExcelUploadDialog from "@/components/settings/ExcelUploadDialog";
import type { Faq } from "@/components/settings/types";

export default function FaqsTab({ initialFaqs }: { initialFaqs: Faq[] }) {
  const router = useRouter();
  const [search, setSearch] = useState("");
  const [dialogOpen, setDialogOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editingFaq, setEditingFaq] = useState<Faq | null>(null);

  const filtered = initialFaqs.filter(
    (f) => f.question.includes(search) || f.answer.includes(search)
  );

  async function remove(id: number) {
    if (!confirm("از حذف این سوال مطمئن هستید؟")) return;
    const res = await fetch(`/api/proxy/faqs/${id}`, { method: "DELETE" });
    if (!res.ok) {
      toast.error("حذف ناموفق بود");
      return;
    }
    toast.success("سوال حذف شد");
    router.refresh();
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight">سوالات متداول</h2>
        <p className="text-sm text-muted-foreground">پایگاه دانش پاسخگویی دستیار فروش</p>
      </div>

      <div className="flex items-center gap-2">
        <div className="relative flex-1">
          <Search className="absolute right-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="جستجوی سوالات متداول…"
            className="pr-8"
          />
        </div>
        <Button variant="outline" size="icon" onClick={() => setUploadOpen(true)}>
          <Upload className="size-4" />
        </Button>
        <Button
          size="icon"
          onClick={() => {
            setEditingFaq(null);
            setDialogOpen(true);
          }}
        >
          <Plus className="size-4" />
        </Button>
      </div>

      <div className="space-y-2">
        {filtered.map((f) => (
          <Card key={f.id}>
            <CardContent className="flex items-start justify-between gap-3 pt-6">
              <div className="space-y-1">
                <p className="font-medium">{f.question}</p>
                <p className="text-sm text-muted-foreground">{f.answer}</p>
              </div>
              <div className="flex shrink-0 gap-1">
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => {
                    setEditingFaq(f);
                    setDialogOpen(true);
                  }}
                >
                  <Pencil className="size-4" />
                </Button>
                <Button
                  variant="ghost"
                  size="icon"
                  onClick={() => remove(f.id)}
                  className="text-destructive hover:text-destructive"
                >
                  <Trash2 className="size-4" />
                </Button>
              </div>
            </CardContent>
          </Card>
        ))}
        {filtered.length === 0 && (
          <p className="py-6 text-center text-sm text-muted-foreground">سوالی یافت نشد.</p>
        )}
      </div>

      <AddFaqDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        editingFaq={editingFaq}
        onSaved={() => router.refresh()}
      />
      <ExcelUploadDialog
        open={uploadOpen}
        onOpenChange={setUploadOpen}
        title="آپلود فایل اکسل سوالات متداول"
        requiredColumnsHint="سوال (یا question) و جواب (یا answer)"
        templateUrl="/api/proxy/faqs/template"
        uploadUrl="/api/proxy/faqs/bulk"
        onUploaded={() => router.refresh()}
      />
    </div>
  );
}
