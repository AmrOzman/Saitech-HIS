"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { apiFetch } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

interface BatchRow {
  id: string;
  item_id: string;
  lot_number: string;
  expiry_date: string;
  qty_on_hand: string;
  unit_cost: string;
}

export default function PharmacyInventoryPage() {
  const { t } = useI18n();
  const [batches, setBatches] = useState<BatchRow[]>([]);
  const [expiring, setExpiring] = useState<BatchRow[]>([]);

  useEffect(() => {
    Promise.all([
      apiFetch<BatchRow[]>("/pharmacy/batches"),
      apiFetch<BatchRow[]>("/pharmacy/alerts/expiring?days_ahead=90"),
    ])
      .then(([b, ex]) => {
        setBatches(b);
        setExpiring(ex);
      })
      .catch(() => {});
  }, []);

  return (
    <AppShell>
      <div className="space-y-6">
        <h1 className="text-xl font-bold text-slate-900">{t("pharmacyInv")}</h1>

        <div className="rounded-xl border border-amber-200 bg-amber-50 p-4">
          <div className="font-bold text-amber-900">
            Early Expiry Alerts (&lt;= 90 Days): {expiring.length} Batch(es)
          </div>
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5">
          <table className="w-full text-start text-sm">
            <thead>
              <tr className="border-b text-slate-500">
                <th className="py-2">Lot / Batch</th>
                <th className="py-2">Expiry Date (FEFO Order)</th>
                <th className="py-2">Qty On Hand</th>
                <th className="py-2">Unit Cost</th>
              </tr>
            </thead>
            <tbody>
              {batches.map((b) => (
                <tr key={b.id} className="border-b border-slate-100">
                  <td className="py-2 font-mono font-semibold">{b.lot_number}</td>
                  <td className="py-2">{b.expiry_date}</td>
                  <td className="py-2 font-mono">{b.qty_on_hand}</td>
                  <td className="py-2 font-mono">{b.unit_cost}</td>
                </tr>
              ))}
              {batches.length === 0 && (
                <tr>
                  <td colSpan={4} className="py-6 text-center text-slate-400">
                    No batches in stock yet.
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
