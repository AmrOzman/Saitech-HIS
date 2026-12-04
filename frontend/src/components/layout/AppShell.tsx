"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import {
  Activity,
  Building2,
  ClipboardList,
  DollarSign,
  FlaskConical,
  Languages,
  LayoutDashboard,
  LogOut,
  Pill,
  Settings,
  ShoppingCart,
  Stethoscope,
  Users,
  BedDouble,
} from "lucide-react";
import { PublicBranding, apiFetch, clearAuthTokens } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export function AppShell({ children }: { children: React.ReactNode }) {
  const { locale, toggleLocale, t } = useI18n();
  const pathname = usePathname();
  const router = useRouter();
  const [branding, setBranding] = useState<PublicBranding | null>(null);

  useEffect(() => {
    apiFetch<PublicBranding>("/core/settings/public", { skipAuth: true })
      .then((b) => setBranding(b))
      .catch(() => {});
  }, []);

  const isPharmacyOnly = branding?.app_mode === "pharmacy";

  const navItems = [
    { href: "/", label: t("dashboard"), icon: LayoutDashboard, show: true },
    { href: "/his/reception", label: t("reception"), icon: ClipboardList, show: !isPharmacyOnly },
    { href: "/his/physician", label: t("physician"), icon: Stethoscope, show: !isPharmacyOnly },
    { href: "/his/inpatient", label: t("inpatient"), icon: BedDouble, show: !isPharmacyOnly },
    { href: "/his/ot", label: t("ot"), icon: Activity, show: !isPharmacyOnly },
    { href: "/lis", label: t("lis"), icon: FlaskConical, show: !isPharmacyOnly },
    { href: "/pharmacy/pos", label: t("pharmacyPos"), icon: ShoppingCart, show: true },
    { href: "/pharmacy/inventory", label: t("pharmacyInv"), icon: Pill, show: true },
    { href: "/accountant", label: t("accountant"), icon: DollarSign, show: true },
    { href: "/hr", label: t("hr"), icon: Users, show: !isPharmacyOnly },
    { href: "/admin", label: t("admin"), icon: Settings, show: true },
  ].filter((item) => item.show);

  const brandName = isPharmacyOnly
    ? locale === "ar"
      ? branding?.pharmacy_brand_ar || t("brandPharmacy")
      : branding?.pharmacy_brand_en || t("brandPharmacy")
    : locale === "ar"
      ? branding?.hospital_name_ar || t("brandHis")
      : branding?.hospital_name_en || t("brandHis");

  const handleLogout = () => {
    clearAuthTokens();
    router.push("/");
  };

  return (
    <div className="flex min-h-screen bg-slate-50 text-slate-900">
      <aside className="no-print flex w-64 shrink-0 flex-col border-e border-slate-200 bg-white">
        <div className="flex items-center gap-3 border-b border-slate-200 px-4 py-4">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-brand-600 text-white">
            <Building2 className="h-5 w-5" />
          </div>
          <div className="min-w-0">
            <div className="truncate text-sm font-bold text-slate-900">{brandName}</div>
            <div className="text-[11px] font-medium text-brand-700">
              {isPharmacyOnly ? t("brandPharmacy") : `${t("brandHis")} · ${t("brandAccountant")}`}
            </div>
          </div>
        </div>

        <nav className="flex-1 space-y-1 p-3">
          {navItems.map((item) => {
            const Icon = item.icon;
            const active = pathname === item.href;
            return (
              <Link
                key={item.href}
                href={item.href}
                className={`flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium transition ${
                  active
                    ? "bg-brand-50 text-brand-700"
                    : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </Link>
            );
          })}
        </nav>

        <div className="space-y-2 border-t border-slate-200 p-3">
          <button
            type="button"
            onClick={toggleLocale}
            className="flex w-full items-center justify-center gap-2 rounded-lg border border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-100"
          >
            <Languages className="h-4 w-4" />
            <span>{t("languageToggle")}</span>
          </button>
          <button
            type="button"
            onClick={handleLogout}
            className="flex w-full items-center justify-center gap-2 rounded-lg px-3 py-2 text-xs font-semibold text-rose-600 hover:bg-rose-50"
          >
            <LogOut className="h-4 w-4" />
            <span>{t("logout")}</span>
          </button>
        </div>
      </aside>

      <main className="flex-1 overflow-x-auto p-6">{children}</main>
    </div>
  );
}
