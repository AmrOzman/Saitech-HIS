"use client";

import React from "react";
import { AppShell } from "@/components/layout/AppShell";
import { useI18n } from "@/lib/i18n";

export default function OtPage() {
  const { t, locale } = useI18n();
  return (
    <AppShell>
      <div className="space-y-4">
        <h1 className="text-xl font-bold text-slate-900">{t("ot")}</h1>
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="font-bold text-slate-800">
              {locale === "ar" ? "حجز العمليات وقائمة ما قبل العملية" : "Surgery Booking & Pre-Op Checklist"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              WHO Sign-In / Time-Out / Sign-Out, Surgical Packages, Anesthesia & Surgeon Notes (/api/v1/his/ot/surgeries)
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="font-bold text-slate-800">
              {locale === "ar" ? "استهلاك المستودع الآلي والإفاقة PACU" : "OT Consumables FEFO Auto-Deduction & PACU"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Auto-creates FEFO GDN + Aldrete Recovery Room scoring (/api/v1/his/ot/surgeries/&#123;id&#125;/consumables & /pacu)
            </p>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
