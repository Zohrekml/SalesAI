"use client";

import { useRef, useState, type ComponentType } from "react";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Loader2, Upload } from "lucide-react";
import { cn } from "@/lib/utils";

export default function ImageUploadField({
  value,
  onChange,
  label = "آپلود تصویر",
  hint,
  icon: Icon = Upload,
  previewShape = "rounded-md",
  showUrlInput = false,
}: {
  value: string;
  onChange: (url: string) => void;
  label?: string;
  hint?: string;
  icon?: ComponentType<{ className?: string }>;
  previewShape?: "rounded-full" | "rounded-md";
  showUrlInput?: boolean;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [uploading, setUploading] = useState(false);

  async function handleFile(file: File) {
    setUploading(true);
    const formData = new FormData();
    formData.append("file", file);

    const res = await fetch("/api/proxy/uploads", { method: "POST", body: formData });
    setUploading(false);

    if (!res.ok) {
      const data = await res.json().catch(() => ({}));
      toast.error(data.detail ?? "آپلود تصویر ناموفق بود");
      return;
    }

    const data = await res.json();
    onChange(data.url);
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-3">
        {value ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={value}
            alt="پیش‌نمایش"
            className={cn("size-16 object-cover bg-muted", previewShape)}
          />
        ) : (
          <div
            className={cn(
              "flex size-16 items-center justify-center bg-muted text-muted-foreground",
              previewShape
            )}
          >
            بدون تصویر
          </div>
        )}
        <div className="space-y-1">
          <Button
            type="button"
            variant="outline"
            size="sm"
            className="gap-2"
            disabled={uploading}
            onClick={() => inputRef.current?.click()}
          >
            {uploading ? <Loader2 className="size-4 animate-spin" /> : <Icon className="size-4" />}
            {label}
          </Button>
          {hint && <p className="text-xs text-muted-foreground">{hint}</p>}
        </div>
        <input
          ref={inputRef}
          type="file"
          accept="image/png,image/jpeg,image/webp"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0];
            if (file) handleFile(file);
            e.target.value = "";
          }}
        />
      </div>
      {showUrlInput && (
        <Input
          placeholder="لینک تصویر"
          value={value}
          onChange={(e) => onChange(e.target.value)}
        />
      )}
    </div>
  );
}
