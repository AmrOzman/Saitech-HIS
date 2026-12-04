"use client";

import React from "react";
import { PublicBranding } from "@/lib/api";

/** Deterministic SVG barcode visual (Code128-style pattern) with human-readable label. */
export function BarcodeLabel({
  code,
  title,
  subtitle,
}: {
  code: string;
  title: string;
  subtitle?: string;
}) {
  const bars: number[] = [];
  for (let i = 0; i < code.length; i++) {
    const charCode = code.charCodeAt(i);
    bars.push(1 + (charCode % 3), 1 + ((charCode >> 2) % 2), 1 + ((charCode >> 4) % 3), 1);
  }
  let x = 4;
  const rects = bars.map((w, idx) => {
    const rect = idx % 2 === 0 ? <rect key={idx} x={x} y={2} width={w} height={28} fill="#000" /> : null;
    x += w;
    return rect;
  });

  return (
    <div className="print-area-barcode border border-slate-300 bg-white p-2 text-center text-black">
      <div className="truncate text-[10px] font-bold">{title}</div>
      {subtitle && <div className="truncate text-[9px] text-slate-700">{subtitle}</div>}
      <svg viewBox={`0 0 ${Math.max(x + 4, 80)} 32`} className="mx-auto my-1 h-8 w-full">
        {rects}
      </svg>
      <div className="font-mono text-[10px] font-semibold tracking-wider">{code}</div>
    </div>
  );
}

/** 80mm Thermal POS & Cashier Receipt Template. */
export function ThermalReceipt80mm({
  branding,
  receiptNo,
  dateStr,
  lines,
  subtotal,
  discount,
  tax,
  total,
  paid,
  change,
}: {
  branding?: PublicBranding | null;
  receiptNo: string;
  dateStr: string;
  lines: Array<{ name: string; qty: string; price: string; total: string; lot?: string }>;
  subtotal: string;
  discount: string;
  tax: string;
  total: string;
  paid: string;
  change: string;
}) {
  const sym = branding?.currency_symbol || "SAR";
  return (
    <div className="print-area-80mm mx-auto border border-slate-300 bg-white p-3 font-mono text-xs text-black">
      <div className="border-b border-dashed border-black pb-2 text-center">
        <div className="text-sm font-bold">{branding?.pharmacy_brand_en || "Saitech Pharmacy"}</div>
        <div className="text-xs font-bold">{branding?.hospital_name_ar || "صيدلية سايتك"}</div>
        <div className="mt-1 text-[11px]">Receipt: {receiptNo}</div>
        <div className="text-[10px]">{dateStr}</div>
      </div>

      <table className="my-2 w-full text-[11px]">
        <thead>
          <tr className="border-b border-black text-start">
            <th>Item</th>
            <th className="text-center">Qty</th>
            <th className="text-end">Total</th>
          </tr>
        </thead>
        <tbody>
          {lines.map((ln, idx) => (
            <tr key={idx} className="border-b border-dotted border-slate-400">
              <td className="py-1">
                <div>{ln.name}</div>
                {ln.lot && <div className="text-[9px] text-slate-600">LOT: {ln.lot}</div>}
              </td>
              <td className="text-center">{ln.qty}</td>
              <td className="text-end">{ln.total}</td>
            </tr>
          ))}
        </tbody>
      </table>

      <div className="space-y-0.5 border-t border-dashed border-black pt-2 text-[11px]">
        <div className="flex justify-between"><span>Subtotal</span><span>{subtotal} {sym}</span></div>
        <div className="flex justify-between"><span>Discount</span><span>{discount} {sym}</span></div>
        <div className="flex justify-between"><span>Tax</span><span>{tax} {sym}</span></div>
        <div className="flex justify-between border-t border-black pt-1 text-xs font-bold">
          <span>TOTAL</span><span>{total} {sym}</span>
        </div>
        <div className="flex justify-between"><span>Paid</span><span>{paid} {sym}</span></div>
        <div className="flex justify-between"><span>Change</span><span>{change} {sym}</span></div>
      </div>

      <div className="mt-3 flex justify-center">
        <BarcodeLabel code={receiptNo} title="THANK YOU / شكراً لزيارتكم" />
      </div>
    </div>
  );
}

/** A4 Official Laboratory Report Print Template. */
export function LabReportA4({
  branding,
  report,
}: {
  branding?: PublicBranding | null;
  report: {
    lab_no: string;
    status: string;
    verified_at?: string | null;
    patient: {
      mrn: string;
      full_name_en: string;
      full_name_ar: string;
      gender: string;
      date_of_birth: string;
    };
    results: Array<{
      test_code: string;
      name_en: string;
      name_ar: string;
      value: string;
      unit?: string | null;
      flag: string;
      reference_range: string;
      is_verified: boolean;
    }>;
  };
}) {
  return (
    <div className="print-area-a4 mx-auto border border-slate-300 bg-white p-6 text-black shadow-sm">
      <div className="flex items-start justify-between border-b-2 border-brand-700 pb-4">
        <div>
          <h1 className="text-xl font-bold text-brand-900">
            {branding?.hospital_name_en || "Saitech Medical Center"}
          </h1>
          <h2 className="text-base font-semibold text-slate-700">
            {branding?.hospital_name_ar || "مركز سايتك الطبي"}
          </h2>
          <p className="mt-1 text-xs text-slate-600">Laboratory Department / قسم المختبرات الطبية</p>
        </div>
        <div className="text-end">
          <div className="font-mono text-sm font-bold">Lab No: {report.lab_no}</div>
          <div className="text-xs text-slate-600">Status: {report.status.toUpperCase()}</div>
          {report.verified_at && (
            <div className="text-xs text-slate-600">Verified: {report.verified_at.slice(0, 16)}</div>
          )}
        </div>
      </div>

      <div className="my-4 grid grid-cols-2 gap-3 rounded border border-slate-200 bg-slate-50 p-3 text-sm">
        <div><span className="font-semibold">Patient:</span> {report.patient.full_name_en} / {report.patient.full_name_ar}</div>
        <div><span className="font-semibold">MRN:</span> <span className="font-mono">{report.patient.mrn}</span></div>
        <div><span className="font-semibold">Gender:</span> {report.patient.gender}</div>
        <div><span className="font-semibold">DOB:</span> {report.patient.date_of_birth}</div>
      </div>

      <table className="w-full border-collapse text-sm">
        <thead>
          <tr className="border-b-2 border-slate-400 bg-slate-100 text-start">
            <th className="p-2">Test / الفحص</th>
            <th className="p-2">Result</th>
            <th className="p-2">Unit</th>
            <th className="p-2">Flag</th>
            <th className="p-2">Reference Range</th>
          </tr>
        </thead>
        <tbody>
          {report.results.map((r, idx) => (
            <tr key={idx} className="border-b border-slate-200">
              <td className="p-2">
                <div className="font-medium">{r.name_en}</div>
                <div className="text-xs text-slate-500">{r.name_ar} ({r.test_code})</div>
              </td>
              <td className="p-2 font-mono font-bold">{r.value || "—"}</td>
              <td className="p-2 text-xs">{r.unit || ""}</td>
              <td className="p-2">
                <span
                  className={`rounded px-2 py-0.5 text-xs font-bold ${
                    r.flag === "HH" || r.flag === "LL"
                      ? "bg-red-600 text-white"
                      : r.flag === "H" || r.flag === "L"
                      ? "bg-amber-200 text-amber-900"
                      : "bg-emerald-100 text-emerald-800"
                  }`}
                >
                  {r.flag}
                </span>
              </td>
              <td className="p-2 font-mono text-xs">{r.reference_range || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
