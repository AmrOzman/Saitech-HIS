import type { Metadata } from "next";
import "./globals.css";
import { I18nProvider } from "@/lib/i18n";

export const metadata: Metadata = {
  title: "Saitech HIS · Accountant · Saitech Pharmacy",
  description: "Enterprise White-Label Hospital Information System, LIS & Pharmacy ERP",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="ar" dir="rtl" suppressHydrationWarning>
      <body>
        <I18nProvider initialLocale="ar">{children}</I18nProvider>
      </body>
    </html>
  );
}
