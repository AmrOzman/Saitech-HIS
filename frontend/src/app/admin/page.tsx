"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function AdminPage() {
  const { t } = useI18n();
  const [settings, setSettings] = useState<any | null>(null);
  const [sequences, setSequences] = useState<any[]>([]);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    Promise.all([
      apiFetch<any>("/core/settings"),
      apiFetch<any[]>("/core/sequences"),
    ])
      .then(([s, seq]) => {
        setSettings(s);
        setSequences(seq);
      })
      .catch(() => {});
  }, []);

  const saveSettings = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    const updated = await apiFetch<any>("/core/settings", {
      method: "PUT",
      body: JSON.stringify({
        hospital_name_en: settings.hospital_name_en,
        hospital_name_ar: settings.hospital_name_ar,
        pharmacy_brand_en: settings.pharmacy_brand_en,
        pharmacy_brand_ar: settings.pharmacy_brand_ar,
        currency_code: settings.currency_code,
        currency_symbol: settings.currency_symbol,
        enabled_modules: settings.enabled_modules,
      }),
    });
    setSettings(updated);
    setMsg("White-label settings saved & audited.");
  };

  const toggleSpecialty = (key: string) => {
    if (!settings) return;
    setSettings({
      ...settings,
      enabled_modules: {
        ...settings.enabled_modules,
        [key]: !settings.enabled_modules[key],
      },
    });
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <h1 className="text-xl font-bold text-slate-900">{t("admin")}</h1>
        {msg && <div className="rounded-lg bg-emerald-50 px-4 py-2 text-sm text-emerald-900">{msg}</div>}

        {settings && (
          <form onSubmit={saveSettings} className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
            <h2 className="font-bold text-slate-800">White-Label Branding & Toggleable Clinical Modules</h2>
            <div className="grid gap-3 md:grid-cols-2">
              <input
                type="text"
                value={settings.hospital_name_en}
                onChange={(e) => setSettings({ ...settings, hospital_name_en: e.target.value })}
                className="rounded-lg border px-3 py-2 text-sm"
                placeholder="Hospital Name (EN)"
              />
              <input
                type="text"
                value={settings.hospital_name_ar}
                onChange={(e) => setSettings({ ...settings, hospital_name_ar: e.target.value })}
                className="rounded-lg border px-3 py-2 text-sm"
                placeholder="اسم المستشفى (عربي)"
              />
              <input
                type="text"
                value={settings.currency_code}
                onChange={(e) =>
                  setSettings({
                    ...settings,
                    currency_code: e.target.value,
                    currency_symbol: e.target.value,
                  })
                }
                className="rounded-lg border px-3 py-2 text-sm"
                placeholder="Currency"
              />
            </div>

            <div className="flex flex-wrap gap-3 pt-2">
              {Object.entries(settings.enabled_modules || {}).map(([key, enabled]) => (
                <label key={key} className="flex items-center gap-2 rounded border px-3 py-1.5 text-xs font-medium">
                  <input
                    type="checkbox"
                    checked={Boolean(enabled)}
                    onChange={() => toggleSpecialty(key)}
                  />
                  <span>{key}</span>
                </label>
              ))}
            </div>

            <button
              type="submit"
              className="rounded-lg bg-brand-600 px-5 py-2 text-sm font-semibold text-white"
            >
              {t("save")}
            </button>
          </form>
        )}

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <h2 className="mb-3 font-bold text-slate-800">Document Sequences (Reset to 0 / Next = 1 via clean_seed)</h2>
          <div className="grid gap-2 sm:grid-cols-3 md:grid-cols-4">
            {sequences.map((s) => (
              <div key={s.id} className="rounded border border-slate-200 p-2 text-xs">
                <div className="font-bold">{s.doc_type}</div>
                <div className="font-mono text-slate-500">
                  {s.prefix}-{String(s.current_value + 1).padStart(s.padding, "0")} (next)
                </div>
              </div>
            ))}
          </div>
        </div>
      </div>
    </AppShell>
  );
}
