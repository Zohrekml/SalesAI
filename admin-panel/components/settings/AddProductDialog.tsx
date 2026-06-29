"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Loader2 } from "lucide-react";
import ImageUploadField from "@/components/settings/shared/ImageUploadField";
import TagInput from "@/components/settings/shared/TagInput";
import type { Product } from "@/components/settings/types";

const EMPTY = { imageUrl: "", title: "", price: "", purchaseUrl: "", description: "", tags: [] as string[] };

function ProductForm({
  editingProduct,
  onOpenChange,
  onSaved,
}: {
  editingProduct: Product | null;
  onOpenChange: (open: boolean) => void;
  onSaved: () => void;
}) {
  const [form, setForm] = useState(
    editingProduct
      ? {
          imageUrl: editingProduct.image_url ?? "",
          title: editingProduct.title,
          price: String(editingProduct.price),
          purchaseUrl: editingProduct.purchase_url,
          description: editingProduct.description,
          tags: editingProduct.tags ?? [],
        }
      : EMPTY
  );
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    const method = editingProduct ? "PATCH" : "POST";
    const url = editingProduct ? `/api/proxy/products/${editingProduct.id}` : "/api/proxy/products";

    const res = await fetch(url, {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        title: form.title,
        price: Number(form.price),
        purchase_url: form.purchaseUrl,
        description: form.description,
        image_url: form.imageUrl || null,
        tags: form.tags,
      }),
    });

    setSaving(false);
    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      toast.error(data.detail ?? "ذخیره ناموفق بود");
      return;
    }

    toast.success("محصول ذخیره شد");
    onOpenChange(false);
    onSaved();
  }

  const valid = form.title.trim() !== "" && form.price.trim() !== "" && !Number.isNaN(Number(form.price));

  return (
    <>
      <DialogHeader>
        <DialogTitle>{editingProduct ? "ویرایش محصول" : "افزودن محصول جدید"}</DialogTitle>
      </DialogHeader>
      <div className="space-y-3">
        <div className="space-y-2">
          <Label>تصویر محصول</Label>
          <ImageUploadField
            value={form.imageUrl}
            onChange={(v) => setForm({ ...form, imageUrl: v })}
            label="آپلود تصویر"
            showUrlInput
          />
        </div>
        <div className="space-y-2">
          <Label>نام محصول *</Label>
          <Input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
        </div>
        <div className="space-y-2">
          <Label>قیمت *</Label>
          <div className="flex items-center gap-2">
            <Input
              type="number"
              value={form.price}
              onChange={(e) => setForm({ ...form, price: e.target.value })}
            />
            <span className="shrink-0 text-sm text-muted-foreground">تومان</span>
          </div>
        </div>
        <div className="space-y-2">
          <Label>لینک محصول</Label>
          <Input
            value={form.purchaseUrl}
            onChange={(e) => setForm({ ...form, purchaseUrl: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label>توضیحات</Label>
          <Textarea
            rows={3}
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
          />
        </div>
        <div className="space-y-2">
          <Label>برچسب‌ها</Label>
          <TagInput
            value={form.tags}
            onChange={(tags) => setForm({ ...form, tags })}
            placeholder="یک برچسب بنویسید و Enter بزنید"
          />
        </div>
      </div>
      <DialogFooter>
        <Button variant="outline" onClick={() => onOpenChange(false)}>
          لغو
        </Button>
        <Button onClick={save} disabled={saving || !valid}>
          {saving && <Loader2 className="animate-spin" />}
          {saving ? "در حال ذخیره..." : "افزودن"}
        </Button>
      </DialogFooter>
    </>
  );
}

export default function AddProductDialog({
  open,
  onOpenChange,
  editingProduct,
  onSaved,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  editingProduct: Product | null;
  onSaved: () => void;
}) {
  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        {open && (
          <ProductForm
            key={editingProduct?.id ?? "new"}
            editingProduct={editingProduct}
            onOpenChange={onOpenChange}
            onSaved={onSaved}
          />
        )}
      </DialogContent>
    </Dialog>
  );
}
