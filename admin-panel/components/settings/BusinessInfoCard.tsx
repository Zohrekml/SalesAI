"use client";

import { AccordionItem, AccordionTrigger, AccordionContent } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Star } from "lucide-react";
import ImageUploadField from "@/components/settings/shared/ImageUploadField";
import TagInput from "@/components/settings/shared/TagInput";

export default function BusinessInfoCard({
  logoUrl,
  onLogoUrlChange,
  name,
  onNameChange,
  description,
  onDescriptionChange,
  categories,
  onCategoriesChange,
  supportInfo,
  onSupportInfoChange,
}: {
  logoUrl: string;
  onLogoUrlChange: (v: string) => void;
  name: string;
  onNameChange: (v: string) => void;
  description: string;
  onDescriptionChange: (v: string) => void;
  categories: string[];
  onCategoriesChange: (v: string[]) => void;
  supportInfo: string;
  onSupportInfoChange: (v: string) => void;
}) {
  const complete = Boolean(name && description);

  return (
    <AccordionItem
      value="business"
      className="not-last:border-b-0 rounded-xl border bg-card px-4 ring-1 ring-foreground/10"
    >
      <AccordionTrigger className="hover:no-underline">
        <div className="flex flex-1 items-center justify-between gap-2 pl-2">
          <div>
            <p className="font-medium">اطلاعات کسب‌وکار</p>
            <p className="text-xs font-normal text-muted-foreground">
              نام، لوگو و توضیحاتی که بات برای معرفی کسب‌وکار شما استفاده می‌کند
            </p>
          </div>
          <Badge variant={complete ? "secondary" : "outline"}>
            {complete ? "تکمیل شده" : "تکمیل نشده"}
          </Badge>
        </div>
      </AccordionTrigger>
      <AccordionContent className="space-y-4 pt-2">
        <div className="space-y-2">
          <Label>لوگوی کسب‌وکار</Label>
          <ImageUploadField
            value={logoUrl}
            onChange={onLogoUrlChange}
            label="آپلود لوگو"
            hint="اندازه پیشنهادی: ۲۵۶×۲۵۶ پیکسل"
            icon={Star}
            previewShape="rounded-full"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="business-name">نام کسب‌وکار</Label>
          <Input id="business-name" value={name} onChange={(e) => onNameChange(e.target.value)} />
        </div>
        <div className="space-y-2">
          <Label htmlFor="business-description">توضیح کسب‌وکار</Label>
          <Textarea
            id="business-description"
            rows={3}
            value={description}
            onChange={(e) => onDescriptionChange(e.target.value)}
          />
        </div>
        <div className="space-y-2">
          <Label>دسته‌بندی‌ها</Label>
          <TagInput
            value={categories}
            onChange={onCategoriesChange}
            placeholder="یک دسته‌بندی بنویسید و Enter بزنید"
          />
        </div>
        <div className="space-y-2">
          <Label htmlFor="support-info">اطلاعات پشتیبانی</Label>
          <Textarea
            id="support-info"
            rows={3}
            value={supportInfo}
            onChange={(e) => onSupportInfoChange(e.target.value)}
          />
        </div>
      </AccordionContent>
    </AccordionItem>
  );
}
