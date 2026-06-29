"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { toast } from "sonner";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { FileSpreadsheet, PackagePlus, Send, Camera, Pencil, Trash2 } from "lucide-react";
import AddProductDialog from "@/components/settings/AddProductDialog";
import ExcelUploadDialog from "@/components/settings/ExcelUploadDialog";
import type { Product } from "@/components/settings/types";

const METHODS = [
  {
    key: "excel",
    title: "آپلود اکسل",
    description: "افزودن گروهی محصولات از فایل اکسل",
    icon: FileSpreadsheet,
    disabled: false,
  },
  {
    key: "manual",
    title: "افزودن تک به تک",
    description: "افزودن یک محصول به‌صورت دستی",
    icon: PackagePlus,
    disabled: false,
  },
  {
    key: "telegram",
    title: "خواندن از تلگرام",
    description: "بزودی",
    icon: Send,
    disabled: true,
  },
  {
    key: "instagram",
    title: "خواندن از اینستاگرام",
    description: "بزودی",
    icon: Camera,
    disabled: true,
  },
];

export default function ProductsTab({ initialProducts }: { initialProducts: Product[] }) {
  const router = useRouter();
  const [dialogOpen, setDialogOpen] = useState(false);
  const [uploadOpen, setUploadOpen] = useState(false);
  const [editingProduct, setEditingProduct] = useState<Product | null>(null);

  async function remove(id: number) {
    if (!confirm("از حذف این محصول مطمئن هستید؟")) return;
    const res = await fetch(`/api/proxy/products/${id}`, { method: "DELETE" });
    if (!res.ok) {
      toast.error("حذف ناموفق بود");
      return;
    }
    toast.success("محصول حذف شد");
    router.refresh();
  }

  function handleMethodClick(key: string) {
    if (key === "excel") setUploadOpen(true);
    if (key === "manual") {
      setEditingProduct(null);
      setDialogOpen(true);
    }
  }

  return (
    <div className="space-y-6">
      <div>
        <h2 className="text-xl font-semibold tracking-tight">محصولات</h2>
        <p className="text-sm text-muted-foreground">
          محصولات فروشگاه خود را به یکی از روش‌های زیر اضافه کنید
        </p>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        {METHODS.map(({ key, title, description, icon: Icon, disabled }) => (
          <Card
            key={key}
            className={disabled ? "opacity-60" : "cursor-pointer hover:bg-muted/50"}
            onClick={() => !disabled && handleMethodClick(key)}
          >
            <CardContent className="flex flex-col items-start gap-2 pt-6">
              <div className="flex size-9 items-center justify-center rounded-md bg-primary/10 text-primary">
                <Icon className="size-5" />
              </div>
              <p className="font-medium">{title}</p>
              {disabled ? (
                <Badge variant="outline">{description}</Badge>
              ) : (
                <p className="text-xs text-muted-foreground">{description}</p>
              )}
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardContent className="pt-6">
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>عکس</TableHead>
                <TableHead>نام</TableHead>
                <TableHead>قیمت</TableHead>
                <TableHead>عملیات</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {initialProducts.map((p) => (
                <TableRow key={p.id}>
                  <TableCell>
                    {p.image_url ? (
                      // eslint-disable-next-line @next/next/no-img-element
                      <img src={p.image_url} alt={p.title} className="size-10 rounded object-cover" />
                    ) : (
                      <span className="text-muted-foreground">—</span>
                    )}
                  </TableCell>
                  <TableCell className="font-medium">{p.title}</TableCell>
                  <TableCell>{p.price.toLocaleString("fa-IR")} تومان</TableCell>
                  <TableCell>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => {
                        setEditingProduct(p);
                        setDialogOpen(true);
                      }}
                    >
                      <Pencil className="size-4" />
                    </Button>
                    <Button
                      variant="ghost"
                      size="icon"
                      onClick={() => remove(p.id)}
                      className="text-destructive hover:text-destructive"
                    >
                      <Trash2 className="size-4" />
                    </Button>
                  </TableCell>
                </TableRow>
              ))}
              {initialProducts.length === 0 && (
                <TableRow>
                  <TableCell colSpan={4} className="text-center text-muted-foreground">
                    هنوز محصولی ثبت نشده است.
                  </TableCell>
                </TableRow>
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <AddProductDialog
        open={dialogOpen}
        onOpenChange={setDialogOpen}
        editingProduct={editingProduct}
        onSaved={() => router.refresh()}
      />
      <ExcelUploadDialog
        open={uploadOpen}
        onOpenChange={setUploadOpen}
        title="آپلود فایل اکسل محصولات"
        requiredColumnsHint="نام محصول، قیمت (الزامی)، لینک محصول، لینک تصویر، توضیحات، برچسب‌ها"
        templateUrl="/api/proxy/products/template"
        uploadUrl="/api/proxy/products/bulk"
        onUploaded={() => router.refresh()}
      />
    </div>
  );
}
