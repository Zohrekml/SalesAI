"use client";

import { AccordionItem, AccordionTrigger, AccordionContent } from "@/components/ui/accordion";
import { Badge } from "@/components/ui/badge";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectTrigger,
  SelectValue,
  SelectContent,
  SelectItem,
} from "@/components/ui/select";

export const TONE_OPTIONS = [
  {
    label: "پرانرژی و هیجان‌زده",
    value:
      "پرانرژی، هیجان‌زده و با شور و اشتیاق زیاد صحبت کن؛ از کلمات پرانرژی و حس مثبت برای جذب مشتری استفاده کن.",
  },
  {
    label: "رسمی و حرفه‌ای",
    value:
      "رسمی، محترمانه و حرفه‌ای صحبت کن؛ از ادبیات رسمی فارسی استفاده کن و از شوخی یا کلمات عامیانه پرهیز کن.",
  },
  {
    label: "دوستانه و صمیمی",
    value: "دوستانه و حرفه‌ای",
  },
  {
    label: "آرام و مشاوره‌ای",
    value:
      "آرام، با حوصله و در نقش یک مشاور دلسوز صحبت کن؛ عجله‌ای در فروش نداشته باش و با پرسیدن سوال نیاز مشتری را بفهم.",
  },
];

export default function PersonalityCard({
  toneStyle,
  onToneStyleChange,
}: {
  toneStyle: string;
  onToneStyleChange: (v: string) => void;
}) {
  const selected = TONE_OPTIONS.find((o) => o.value === toneStyle)?.label;

  return (
    <AccordionItem
      value="personality"
      className="not-last:border-b-0 rounded-xl border bg-card px-4 ring-1 ring-foreground/10"
    >
      <AccordionTrigger className="hover:no-underline">
        <div className="flex flex-1 items-center justify-between gap-2 pl-2">
          <div>
            <p className="font-medium">شخصیت بات</p>
            <p className="text-xs font-normal text-muted-foreground">
              لحنی که بات در گفتگو با مشتریان از آن استفاده می‌کند
            </p>
          </div>
          <Badge variant={selected ? "secondary" : "outline"}>
            {selected ? "تکمیل شده" : "تکمیل نشده"}
          </Badge>
        </div>
      </AccordionTrigger>
      <AccordionContent className="space-y-2 pt-2">
        <Label>لحن</Label>
        <Select
          value={selected}
          onValueChange={(label) => {
            const option = TONE_OPTIONS.find((o) => o.label === label);
            if (option) onToneStyleChange(option.value);
          }}
        >
          <SelectTrigger className="w-full">
            <SelectValue placeholder="یک لحن انتخاب کنید">
              {(value: string | null) => value ?? "یک لحن انتخاب کنید"}
            </SelectValue>
          </SelectTrigger>
          <SelectContent>
            {TONE_OPTIONS.map((option) => (
              <SelectItem key={option.label} value={option.label}>
                {option.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        <p className="text-xs text-muted-foreground">
          بات دقیقاً مطابق همین لحن در گفتگو با مشتریان رفتار خواهد کرد.
        </p>
      </AccordionContent>
    </AccordionItem>
  );
}
