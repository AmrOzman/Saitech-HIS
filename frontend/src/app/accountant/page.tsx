"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function AccountantPage() {
  const { t, locale } = useI18n();
  const [tab, setTab] = useState<"tb" | "pnl" | "bs" | "coa">("tb");
  const [tb, setTb] = useState<any | null>(null);
  const [pnl, setPnl] = useState<any | null>(null);
  const [bs, setBs] = useState<any | null>(null);
  const [accounts, setAccounts] = useState<any[]>([]);
  const [costCenters, setCostCenters] = useState<any[]>([]);
  const [selectedCc, setSelectedCc] = useState("");

  useEffect(() => {
    Promise.all([
      apiFetch<any[]>("/accountant/accounts"),
      apiFetch<any[]>("/accountant/cost-centers"),
      apiFetch<any>("/accountant/reports/trial-balance"),
      apiFetch<any>("/accountant/reports/income-statement"),
      apiFetch<any>("/accountant/reports/balance-sheet"),
    ])
      .then(([accs, ccs, tbData, pnlData, bsData]) => {
        setAccounts(accs);
        setCostCenters(ccs);
        setTb(tbData);
        setPnl(pnlData);
        setBs(bsData);
      })
      .catch(() => {});
  }, []);

  const loadDepartmentPnl = async (ccId: string) => {
    setSelectedCc(ccId);
    const url = ccId
      ? `/accountant/reports/income-statement?cost_center_id=${ccId}`
      : "/accountant/reports/income-statement";
    const data = await apiFetch<any>(url);
    setPnl(data);
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="no-print flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-bold text-slate-900">{t("accountant")}</h1>
          <div className="flex flex-wrap gap-2">
            {(
              [
                ["tb", t("trialBalance")],
                ["pnl", t("incomeStatement")],
                ["bs", t("balanceSheet")],
                ["coa", "Chart of Accounts"],
              ] as const
            ).map(([key, label]) => (
              <button
                key={key}
                type="button"
                onClick={() => setTab(key)}
                className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                  tab === key ? "bg-brand-600 text-white" : "border bg-white text-slate-700"
                }`}
              >
                {label}
              </button>
            ))}
            <button
              type="button"
              onClick={() => window.print()}
              className="rounded-lg bg-slate-900 px-3 py-1.5 text-sm font-semibold text-white"
            >
              {t("printA4")}
            </button>
          </div>
        </div>

        {tab === "tb" && tb && (
          <div className="print-area-a4 rounded-xl border border-slate-200 bg-white p-5">
            <div className="mb-4 flex justify-between">
              <h2 className="font-bold text-slate-800">{t("trialBalance")}</h2>
              <span className="rounded bg-emerald-100 px-2 py-0.5 text-xs font-bold text-emerald-800">
                {tb.is_balanced ? "BALANCED" : "UNBALANCED"} ({tb.total_debit} / {tb.total_credit})
              </span>
            </div>
            <table className="w-full text-start text-sm">
              <thead>
                <tr className="border-b text-slate-500">
                  <th className="py-2">Code</th>
                  <th className="py-2">Account</th>
                  <th className="py-2 text-end">Debit</th>
                  <th className="py-2 text-end">Credit</th>
                  <th className="py-2 text-end">Net</th>
                </tr>
              </thead>
              <tbody>
                {tb.rows.map((r: any) => (
                  <tr key={r.account_id} className="border-b border-slate-100">
                    <td className="py-2 font-mono">{r.account_code}</td>
                    <td className="py-2">{locale === "ar" ? r.name_ar : r.name_en}</td>
                    <td className="py-2 text-end font-mono">{r.debit}</td>
                    <td className="py-2 text-end font-mono">{r.credit}</td>
                    <td className="py-2 text-end font-mono font-bold">{r.net_balance}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {tab === "pnl" && pnl && (
          <div className="print-area-a4 space-y-4 rounded-xl border border-slate-200 bg-white p-5">
            <div className="no-print flex items-center justify-between gap-3">
              <h2 className="font-bold text-slate-800">{t("incomeStatement")}</h2>
              <select
                value={selectedCc}
                onChange={(e) => loadDepartmentPnl(e.target.value)}
                className="rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
              >
                <option value="">All Departments (Consolidated P&L)</option>
                {costCenters.map((cc) => (
                  <option key={cc.id} value={cc.id}>
                    {cc.code} — {locale === "ar" ? cc.name_ar : cc.name_en}
                  </option>
                ))}
              </select>
            </div>
            <div className="grid gap-4 md:grid-cols-3">
              <div className="rounded-lg bg-emerald-50 p-4">
                <div className="text-xs text-emerald-700">Total Revenue</div>
                <div className="font-mono text-xl font-bold text-emerald-900">{pnl.total_revenue}</div>
              </div>
              <div className="rounded-lg bg-rose-50 p-4">
                <div className="text-xs text-rose-700">Total Expense</div>
                <div className="font-mono text-xl font-bold text-rose-900">{pnl.total_expense}</div>
              </div>
              <div className="rounded-lg bg-brand-50 p-4">
                <div className="text-xs text-brand-700">Net Income</div>
                <div className="font-mono text-xl font-bold text-brand-900">{pnl.net_income}</div>
              </div>
            </div>
          </div>
        )}

        {tab === "bs" && bs && (
          <div className="print-area-a4 space-y-4 rounded-xl border border-slate-200 bg-white p-5">
            <div className="flex justify-between">
              <h2 className="font-bold text-slate-800">{t("balanceSheet")}</h2>
              <span className="rounded bg-emerald-100 px-2 py-0.5 text-xs font-bold text-emerald-800">
                {bs.is_balanced ? "A = L + E BALANCED" : "UNBALANCED"}
              </span>
            </div>
            <div className="grid gap-4 md:grid-cols-3">
              <div className="rounded-lg border p-4">
                <div className="text-xs text-slate-500">Total Assets</div>
                <div className="font-mono text-lg font-bold">{bs.total_assets}</div>
              </div>
              <div className="rounded-lg border p-4">
                <div className="text-xs text-slate-500">Total Liabilities</div>
                <div className="font-mono text-lg font-bold">{bs.total_liabilities}</div>
              </div>
              <div className="rounded-lg border p-4">
                <div className="text-xs text-slate-500">Equity + Net Income</div>
                <div className="font-mono text-lg font-bold">{bs.total_equity_and_income}</div>
              </div>
            </div>
          </div>
        )}

        {tab === "coa" && (
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <table className="w-full text-start text-sm">
              <thead>
                <tr className="border-b text-slate-500">
                  <th className="py-2">Code</th>
                  <th className="py-2">Name</th>
                  <th className="py-2">Type</th>
                  <th className="py-2">Direct Post</th>
                </tr>
              </thead>
              <tbody>
                {accounts.map((a) => (
                  <tr key={a.id} className="border-b border-slate-100">
                    <td className="py-2 font-mono">{a.account_code}</td>
                    <td className="py-2">{locale === "ar" ? a.name_ar : a.name_en}</td>
                    <td className="py-2 uppercase">{a.account_type}</td>
                    <td className="py-2">{a.allow_direct_posting ? "Yes" : "Group"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </AppShell>
  );
}
