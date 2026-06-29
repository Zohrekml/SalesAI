import type { Metadata } from "next";
import "./globals.css";
import { Vazirmatn } from "next/font/google";
import { cn } from "@/lib/utils";
import { Toaster } from "@/components/ui/sonner";
import { DirectionProvider } from "@base-ui/react/direction-provider";

const vazirmatn = Vazirmatn({ subsets: ["arabic", "latin"], variable: "--font-sans" });

export const metadata: Metadata = {
  title: "پنل مدیریت دستیار فروش",
  description: "پنل مدیریت فروشگاه برای دستیار فروش هوشمند تلگرام",
};

export default function RootLayout({
  children,
}: Readonly<{ children: React.ReactNode }>) {
  return (
    <html lang="fa" dir="rtl" className={cn("font-sans", vazirmatn.variable)}>
      <body className="min-h-screen">
        <DirectionProvider direction="rtl">
          {children}
          <Toaster richColors position="top-center" />
        </DirectionProvider>
      </body>
    </html>
  );
}
