"use client";

import React from "react";
import { AppShell } from "@/components/layout/AppShell";
import { useI18n } from "@/lib/i18n";

export default function InpatientPage() {
  const { t, locale } = useI18n();
  return (
    <AppShell>
      <div className="space-y-4">
        <h1 className="text-xl font-bold text-slate-900">{t("inpatient")}</h1>
        <div className="grid gap-4 md:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="font-bold text-slate-800">
              {locale === "ar" ? "إدارة الأسرة والتحويلات" : "Ward / Room / Bed Management"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Endpoints: /api/v1/his/wards, /rooms, /beds, /admissions, /transfer-bed, /discharge
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="font-bold text-slate-800">
              {locale === "ar" ? "العلامات الحيوية" : "Nursing Vital Signs"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Temp, BP, Pulse, SpO2, Pain Score, Blood Glucose (/api/v1/his/vitals)
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="font-bold text-slate-800">
              {locale === "ar" ? "سجل إعطاء الأدوية MAR" : "Medication Administration (MAR)"}
            </div>
            <p className="mt-1 text-xs text-slate-500">
              Scheduled doses & nurse administration tracking (/api/v1/his/mar/schedules)
            </p>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
