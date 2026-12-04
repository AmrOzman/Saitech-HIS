"use client";

import React, { useEffect, useRef, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { ThermalReceipt80mm } from "@/components/print/PrintTemplates";
import { PublicBranding, UserProfile, apiFetch } from "@/lib/api";
import { useHotkeys } from "@/lib/hotkeys";
import { useI18n } from "@/lib/i18n";

interface PharmacyItemRow {
  id: string;
  item_code: string;
  barcode: string | null;
  trade_name_en: string;
  trade_name_ar: string;
  sale_price: string;
  tax_rate: string;
}

interface CartLine {
  item: PharmacyItemRow;
  qty: number;
}

export default function PharmacyPosPage() {
  const { t, locale } = useI18n();
  const barcodeRef = useRef<HTMLInputElement>(null);

  const [branding, setBranding] = useState<PublicBranding | null>(null);
  const [branchId, setBranchId] = useState("");
  const [pharmacyLocId, setPharmacyLocId] = useState("");
  const [items, setItems] = useState<PharmacyItemRow[]>([]);
  const [search, setSearch] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [paidAmount, setPaidAmount] = useState("0");
  const [receipt, setReceipt] = useState<any | null>(null);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    (async () => {
      try {
        const [b, me, locs, itemList] = await Promise.all([
          apiFetch<PublicBranding>("/core/settings/public", { skipAuth: true }),
          apiFetch<UserProfile>("/auth/me"),
          apiFetch<Array<{ id: string; location_type: string; code: string }>>("/core/locations"),
          apiFetch<PharmacyItemRow[]>("/pharmacy/items"),
        ]);
        setBranding(b);
        if (me.user.default_branch_id) setBranchId(me.user.default_branch_id);
        const pharmLoc = locs.find((l) => l.location_type === "pharmacy") || locs[0];
        if (pharmLoc) setPharmacyLocId(pharmLoc.id);
        setItems(itemList);
      } catch (e) {
        setMsg(e instanceof Error ? e.message : "Failed to initialize POS");
      }
    })();
  }, []);

  const totalEstimate = cart.reduce((acc, ln) => {
    const price = Number(ln.item.sale_price);
    const tax = Number(ln.item.tax_rate);
    return acc + ln.qty * price * (1 + tax / 100);
  }, 0);

  const checkout = async () => {
    if (cart.length === 0 || !branchId || !pharmacyLocId) return;
    setMsg("");
    try {
      const paid = Number(paidAmount) || totalEstimate;
      const res = await apiFetch<{ sale: any; receipt_80mm: any }>("/pharmacy/pos/sales", {
        method: "POST",
        body: JSON.stringify({
          branch_id: branchId,
          pharmacy_location_id: pharmacyLocId,
          payment_type: "cash",
          paid_amount: paid.toFixed(2),
          items: cart.map((c) => ({ item_id: c.item.id, qty: String(c.qty) })),
        }),
      });
      setReceipt(res.receipt_80mm);
      setCart([]);
      setPaidAmount("0");
      setMsg(`Sale completed: ${res.sale.sale_no}`);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "Checkout failed");
    }
  };

  useHotkeys([
    { key: "F4", handler: () => barcodeRef.current?.focus() },
    { key: "F8", handler: () => setCart([]) },
    { key: "F9", handler: checkout },
    { key: "F10", handler: () => window.print() },
  ]);

  const addToCart = (item: PharmacyItemRow) => {
    setCart((prev) => {
      const idx = prev.findIndex((p) => p.item.id === item.id);
      if (idx >= 0) {
        return prev.map((p, i) => (i === idx ? { ...p, qty: p.qty + 1 } : p));
      }
      return [...prev, { item, qty: 1 }];
    });
  };

  const handleBarcodeEnter = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key !== "Enter") return;
    const match = items.find(
      (i) => i.barcode === search.trim() || i.item_code.toLowerCase() === search.trim().toLowerCase()
    );
    if (match) {
      addToCart(match);
      setSearch("");
    }
  };

  return (
    <AppShell>
      <div className="space-y-5">
        <div className="no-print flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-bold text-slate-900">
            {locale === "ar"
              ? branding?.pharmacy_brand_ar || t("brandPharmacy")
              : branding?.pharmacy_brand_en || t("brandPharmacy")}{" "}
            — POS
          </h1>
          <div className="flex gap-2 text-xs text-slate-600">
            <span className="rounded bg-slate-200 px-2 py-1">{t("barcodeFocus")}</span>
            <span className="rounded bg-slate-200 px-2 py-1">{t("checkout")}</span>
            <span className="rounded bg-slate-200 px-2 py-1">{t("printReceipt")}</span>
          </div>
        </div>

        {msg && (
          <div className="no-print rounded-lg bg-emerald-50 px-4 py-2 text-sm text-emerald-900">
            {msg}
          </div>
        )}

        <div className="no-print grid gap-6 lg:grid-cols-3">
          <div className="space-y-3 rounded-xl border border-slate-200 bg-white p-4 lg:col-span-2">
            <input
              ref={barcodeRef}
              type="text"
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              onKeyDown={handleBarcodeEnter}
              placeholder="Scan Barcode or Search Drug Name (F4)..."
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
            />
            <div className="grid gap-2 sm:grid-cols-2">
              {items
                .filter(
                  (i) =>
                    !search ||
                    i.trade_name_en.toLowerCase().includes(search.toLowerCase()) ||
                    i.trade_name_ar.includes(search) ||
                    (i.barcode || "").includes(search)
                )
                .map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => addToCart(item)}
                    className="flex items-center justify-between rounded-lg border border-slate-200 p-3 text-start hover:border-brand-500 hover:bg-brand-50"
                  >
                    <div>
                      <div className="text-sm font-bold text-slate-900">
                        {locale === "ar" ? item.trade_name_ar : item.trade_name_en}
                      </div>
                      <div className="font-mono text-xs text-slate-500">
                        {item.item_code} {item.barcode ? `· ${item.barcode}` : ""}
                      </div>
                    </div>
                    <span className="font-mono text-sm font-bold text-brand-700">
                      {item.sale_price}
                    </span>
                  </button>
                ))}
            </div>
          </div>

          <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4">
            <h2 className="font-bold text-slate-800">Cart (FEFO Auto-Allocated)</h2>
            <div className="space-y-2">
              {cart.map((ln) => (
                <div key={ln.item.id} className="flex items-center justify-between text-sm">
                  <span className="truncate">
                    {ln.qty}x {locale === "ar" ? ln.item.trade_name_ar : ln.item.trade_name_en}
                  </span>
                  <span className="font-mono font-bold">
                    {(ln.qty * Number(ln.item.sale_price)).toFixed(2)}
                  </span>
                </div>
              ))}
              {cart.length === 0 && <div className="text-xs text-slate-400">Cart is empty</div>}
            </div>
            <div className="border-t pt-3">
              <div className="flex justify-between text-base font-bold">
                <span>Total (incl. Tax)</span>
                <span>{totalEstimate.toFixed(2)}</span>
              </div>
              <input
                type="number"
                step="0.01"
                value={paidAmount}
                onChange={(e) => setPaidAmount(e.target.value)}
                placeholder="Paid Amount"
                className="mt-3 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              />
              <button
                type="button"
                onClick={checkout}
                className="mt-3 w-full rounded-lg bg-emerald-600 py-2.5 text-sm font-semibold text-white hover:bg-emerald-700"
              >
                {t("checkout")}
              </button>
            </div>
          </div>
        </div>

        {receipt && (
          <div className="space-y-3">
            <div className="no-print flex justify-end">
              <button
                type="button"
                onClick={() => window.print()}
                className="rounded-lg bg-slate-900 px-4 py-2 text-xs font-bold text-white"
              >
                {t("print80mm")}
              </button>
            </div>
            <ThermalReceipt80mm
              branding={branding}
              receiptNo={receipt.sale_no}
              dateStr={receipt.sold_at}
              lines={receipt.lines.map((l: any) => ({
                name: locale === "ar" ? l.trade_name_ar : l.trade_name_en,
                qty: l.qty,
                price: l.unit_price,
                total: l.line_total,
                lot: l.lot_number,
              }))}
              subtotal={receipt.subtotal}
              discount={receipt.discount_amount}
              tax={receipt.tax_amount}
              total={receipt.total_amount}
              paid={receipt.paid_amount}
              change={receipt.change_amount}
            />
          </div>
        )}
      </div>
    </AppShell>
  );
}
