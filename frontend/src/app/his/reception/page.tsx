"use client";

import React, { useEffect, useRef, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { BarcodeLabel } from "@/components/print/PrintTemplates";
import { apiFetch, UserProfile } from "@/lib/api";
import { useHotkeys } from "@/lib/hotkeys";
import { useI18n } from "@/lib/i18n";

interface PatientRow {
  id: string;
  mrn: string;
  full_name_en: string;
  full_name_ar: string;
  gender: string;
  date_of_birth: string;
  phone: string | null;
}

export default function ReceptionPage() {
  const { t, locale } = useI18n();
  const searchRef = useRef<HTMLInputElement>(null);
  const nameInputRef = useRef<HTMLInputElement>(null);

  const [patients, setPatients] = useState<PatientRow[]>([]);
  const [branchId, setBranchId] = useState("");
  const [query, setQuery] = useState("");
  const [statusMsg, setStatusMsg] = useState("");
  const [selectedPatient, setSelectedPatient] = useState<PatientRow | null>(null);

  const [fullNameEn, setFullNameEn] = useState("");
  const [fullNameAr, setFullNameAr] = useState("");
  const [gender, setGender] = useState<"M" | "F">("M");
  const [dob, setDob] = useState("1990-01-01");
  const [phone, setPhone] = useState("");

  const loadData = async (q = "") => {
    try {
      const me = await apiFetch<UserProfile>("/auth/me");
      if (me.user.default_branch_id) setBranchId(me.user.default_branch_id);
      const pts = await apiFetch<PatientRow[]>(
        `/his/patients${q ? `?q=${encodeURIComponent(q)}` : ""}`
      );
      setPatients(pts);
    } catch (e) {
      setStatusMsg(e instanceof Error ? e.message : "Load error");
    }
  };

  useEffect(() => {
    loadData();
  }, []);

  useHotkeys([
    { key: "F2", handler: () => nameInputRef.current?.focus() },
    { key: "F4", handler: () => searchRef.current?.focus() },
    { key: "F10", handler: () => window.print() },
  ]);

  const registerPatient = async (e: React.FormEvent) => {
    e.preventDefault();
    setStatusMsg("");
    try {
      const created = await apiFetch<PatientRow>("/his/patients", {
        method: "POST",
        body: JSON.stringify({
          branch_id: branchId,
          full_name_en: fullNameEn,
          full_name_ar: fullNameAr || fullNameEn,
          gender,
          date_of_birth: dob,
          phone: phone || null,
        }),
      });
      setSelectedPatient(created);
      setFullNameEn("");
      setFullNameAr("");
      setPhone("");
      setStatusMsg(`Registered MRN: ${created.mrn}`);
      await loadData(query);
    } catch (err) {
      setStatusMsg(err instanceof Error ? err.message : "Failed to register patient");
    }
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="no-print flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-bold text-slate-900">{t("reception")}</h1>
          <div className="flex gap-2 text-xs text-slate-500">
            <span className="rounded bg-slate-200 px-2 py-1">{t("newPatient")}</span>
            <span className="rounded bg-slate-200 px-2 py-1">{t("barcodeFocus")}</span>
            <span className="rounded bg-slate-200 px-2 py-1">{t("printReceipt")}</span>
          </div>
        </div>

        {statusMsg && (
          <div className="no-print rounded-lg border border-brand-200 bg-brand-50 px-4 py-2 text-sm text-brand-900">
            {statusMsg}
          </div>
        )}

        <div className="no-print grid gap-6 lg:grid-cols-3">
          <form
            onSubmit={registerPatient}
            className="space-y-3 rounded-xl border border-slate-200 bg-white p-5"
          >
            <h2 className="text-base font-bold text-slate-800">{t("newPatient")}</h2>
            <input
              ref={nameInputRef}
              type="text"
              placeholder="Full Name (EN)"
              value={fullNameEn}
              onChange={(e) => setFullNameEn(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              required
            />
            <input
              type="text"
              placeholder="الاسم الكامل (عربي)"
              value={fullNameAr}
              onChange={(e) => setFullNameAr(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="grid grid-cols-2 gap-2">
              <select
                value={gender}
                onChange={(e) => setGender(e.target.value as "M" | "F")}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                <option value="M">Male / ذكر</option>
                <option value="F">Female / أنثى</option>
              </select>
              <input
                type="date"
                value={dob}
                onChange={(e) => setDob(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <input
              type="text"
              placeholder={t("phone")}
              value={phone}
              onChange={(e) => setPhone(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <button
              type="submit"
              className="w-full rounded-lg bg-brand-600 py-2 text-sm font-semibold text-white hover:bg-brand-700"
            >
              {t("save")}
            </button>
          </form>

          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 lg:col-span-2">
            <div className="flex gap-2">
              <input
                ref={searchRef}
                type="text"
                placeholder="Search MRN, Name, National ID, Phone (F4)..."
                value={query}
                onChange={(e) => {
                  setQuery(e.target.value);
                  loadData(e.target.value);
                }}
                className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-start text-sm">
                <thead>
                  <tr className="border-b border-slate-200 text-slate-500">
                    <th className="py-2">{t("mrn")}</th>
                    <th className="py-2">{t("patientName")}</th>
                    <th className="py-2">Gender</th>
                    <th className="py-2">{t("phone")}</th>
                    <th className="py-2">Action</th>
                  </tr>
                </thead>
                <tbody>
                  {patients.map((p) => (
                    <tr key={p.id} className="border-b border-slate-100 hover:bg-slate-50">
                      <td className="py-2 font-mono font-semibold text-brand-700">{p.mrn}</td>
                      <td className="py-2">
                        {locale === "ar" ? p.full_name_ar : p.full_name_en}
                      </td>
                      <td className="py-2">{p.gender}</td>
                      <td className="py-2">{p.phone || "—"}</td>
                      <td className="py-2">
                        <button
                          type="button"
                          onClick={() => setSelectedPatient(p)}
                          className="rounded border border-slate-300 px-2 py-1 text-xs hover:bg-slate-100"
                        >
                          Wristband / Barcode
                        </button>
                      </td>
                    </tr>
                  ))}
                  {patients.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-400">
                        No patients registered yet (clean database).
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>

        {selectedPatient && (
          <div className="rounded-xl border border-slate-200 bg-white p-4">
            <div className="no-print mb-2 flex items-center justify-between">
              <span className="text-sm font-bold">Patient Label Preview</span>
              <button
                type="button"
                onClick={() => window.print()}
                className="rounded bg-slate-800 px-3 py-1 text-xs text-white"
              >
                {t("printBarcode")}
              </button>
            </div>
            <BarcodeLabel
              code={selectedPatient.mrn}
              title={locale === "ar" ? selectedPatient.full_name_ar : selectedPatient.full_name_en}
              subtitle={`DOB: ${selectedPatient.date_of_birth} · ${selectedPatient.gender}`}
            />
          </div>
        )}
      </div>
    </AppShell>
  );
}
