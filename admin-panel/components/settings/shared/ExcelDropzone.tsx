"use client";

import { useRef, useState, type DragEvent } from "react";
import { Button } from "@/components/ui/button";
import { Download, FileSpreadsheet, Upload } from "lucide-react";
import { cn } from "@/lib/utils";

export default function ExcelDropzone({
  onFileSelected,
  templateUrl,
}: {
  onFileSelected: (file: File) => void;
  templateUrl: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [fileName, setFileName] = useState<string | null>(null);
  const [dragging, setDragging] = useState(false);

  function pick(file: File | undefined) {
    if (!file) return;
    setFileName(file.name);
    onFileSelected(file);
  }

  function handleDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragging(false);
    pick(e.dataTransfer.files?.[0]);
  }

  return (
    <div className="space-y-3">
      <div
        onClick={() => inputRef.current?.click()}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={handleDrop}
        className={cn(
          "flex cursor-pointer flex-col items-center gap-2 rounded-lg border-2 border-dashed p-8 text-center transition-colors",
          dragging ? "border-primary bg-primary/5" : "border-border hover:bg-muted/50"
        )}
      >
        {fileName ? (
          <FileSpreadsheet className="size-8 text-primary" />
        ) : (
          <Upload className="size-8 text-muted-foreground" />
        )}
        <p className="text-sm font-medium">
          {fileName ?? "فایل اکسل خود را اینجا بکشید و رها کنید، یا برای انتخاب کلیک کنید"}
        </p>
        <p className="text-xs text-muted-foreground">فرمت‌های پشتیبانی‌شده: .xls، .xlsx</p>
        <input
          ref={inputRef}
          type="file"
          accept=".xls,.xlsx"
          className="hidden"
          onChange={(e) => pick(e.target.files?.[0])}
        />
      </div>
      <Button
        variant="outline"
        size="sm"
        className="gap-2"
        nativeButton={false}
        render={<a href={templateUrl} download />}
      >
        <Download className="size-4" />
        دانلود قالب
      </Button>
    </div>
  );
}
