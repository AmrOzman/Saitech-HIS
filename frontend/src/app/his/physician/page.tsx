"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { PublicBranding, apiFetch } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function PhysicianPage() {
  const { t, locale } = useI18n();
  const [bookings, setBookings] = useState<any[]>([]);
  const [branding, setBranding] = useState<PublicBranding | null>(null);

  useEffect(() => {
    Promise.all([
      apiFetch<PublicBranding>("/core/settings/public", { skipAuth: true }),
      apiFetch<any[]>("/his/bookings"),
    ])
      .then(([b, bkgs]) => {
        setBranding(b);
        setBookings(bkgs);
      })
      .catch(() => {});
  }, []);

  const enabledSpecialties = Object.entries(branding?.enabled_modules || {})
    .filter(([, enabled]) => enabled)
    .map(([key]) => key);

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-bold text-slate-900">{t("physician")}</h1>
          <div className="flex flex-wrap gap-1.5">
            {enabledSpecialties.map((spec) => (
              <span
                key={spec}
                className="rounded-full bg-brand-100 px-2.5 py-0.5 text-xs font-semibold text-brand-800"
              >
                {spec}
              </span>
            ))}
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-3 font-bold text-slate-800">Outpatient Queue</h2>
          <table className="w-full text-start text-sm">
            <thead>
              <tr className="border-b text-slate-500">
                <th className="py-2">Booking #</th>
                <th className="py-2">Queue</th>
                <th className="py-2">Visit Type</th>
                <th className="py-2">Status</th>
                <th className="py-2">Date</th>
              </tr>
            </thead>
            <tbody>
              {bookings.map((b) => (
                <tr key={b.id} className="border-b border-slate-100">
                  <td className="py-2 font-mono font-semibold text-brand-700">{b.booking_no}</td>
                  <td className="py-2 font-bold">#{b.queue_number}</td>
                  <td className="py-2">{b.visit_type}</td>
                  <td className="py-2">{b.status}</td>
                  <td className="py-2">{b.appointment_date}</td>
                </tr>
              ))}
              {bookings.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-400">
                    {locale === "ar" ? "لا توجد مواعيد في الطابور حالياً" : "No queued bookings yet."}
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </div>
    </AppShell>
  );
}
