"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function HrPage() {
  const { t, locale } = useI18n();
  const [employees, setEmployees] = useState<any[]>([]);

  useEffect(() => {
    apiFetch<any[]>("/hr/employees").then(setEmployees).catch(() => {});
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <h1 className="text-xl font-bold text-slate-900">{t("hr")}</h1>
        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <table className="w-full text-start text-sm">
            <thead>
              <tr className="border-b text-slate-500">
                <th className="py-2">Employee #</th>
                <th className="py-2">Name</th>
                <th className="py-2">Category</th>
                <th className="py-2">Job Title</th>
                <th className="py-2 text-end">Basic Salary</th>
              </tr>
            </thead>
            <tbody>
              {employees.map((e) => (
                <tr key={e.id} className="border-b border-slate-100">
                  <td className="py-2 font-mono font-bold text-brand-700">{e.employee_no}</td>
                  <td className="py-2">{locale === "ar" ? e.full_name_ar : e.full_name_en}</td>
                  <td className="py-2 uppercase">{e.staff_category}</td>
                  <td className="py-2">{e.job_title}</td>
                  <td className="py-2 text-end font-mono">{e.basic_salary}</td>
                </tr>
              ))}
              {employees.length === 0 && (
                <tr>
                  <td colSpan={5} className="py-6 text-center text-slate-400">
                    No employees registered yet.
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
