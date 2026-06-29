"use client";

import { useState } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Dialog, DialogContent, DialogFooter, DialogHeader, DialogTitle, DialogDescription } from "@/components/ui/dialog";
import { Loader2 } from "lucide-react";
import ExcelDropzone from "@/components/settings/shared/ExcelDropzone";

export default function ExcelUploadDialog({
  open,
  onOpenChange,
  title,
  requiredColumnsHint,
  templateUrl,
  uploadUrl,
  onUploaded,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  requiredColumnsHint: string;
  templateUrl: string;
  uploadUrl: string;
  onUploaded: () => void;
}) {
  const [file, setFile] = useState<File | null>(null);
  const [uploading, setUploading] = useState(false);

  async function upload() {
    if (!file) return;
    setUploading(true);
    const formData = new FormData();
    formData.append("file", file);

    const res = await fetch(uploadUrl, { method: "POST", body: formData });
    setUploading(false);

    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      toast.error(data.detail ?? "آپلود ناموفق بود");
      return;
    }

    const data = await res.json();
    toast.success(`${data.created} ردیف اضافه شد${data.skipped ? ` (${data.skipped} ردیف نامعتبر رد شد)` : ""}`);
    setFile(null);
    onOpenChange(false);
    onUploaded();
  }

  return (
    <Dialog open={open} onOpenChange={onOpenChange}>
      <DialogContent>
        <DialogHeader>
          <DialogTitle>{title}</DialogTitle>
          <DialogDescription>ستون‌های مورد نیاز: {requiredColumnsHint}</DialogDescription>
        </DialogHeader>
        <ExcelDropzone onFileSelected={setFile} templateUrl={templateUrl} />
        <DialogFooter>
          <Button variant="outline" onClick={() => onOpenChange(false)}>
            لغو
          </Button>
          <Button onClick={upload} disabled={!file || uploading}>
            {uploading && <Loader2 className="animate-spin" />}
            {uploading ? "در حال آپلود..." : "آپلود"}
          </Button>
        </DialogFooter>
      </DialogContent>
    </Dialog>
  );
}
