"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { BarcodeLabel, LabReportA4 } from "@/components/print/PrintTemplates";
import { PublicBranding, apiFetch } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

interface LabOrderRow {
  id: string;
  lab_no: string;
  status: string;
  priority: string;
}

interface AnalyzerRow {
  id: string;
  code: string;
  name: string;
  model: string;
  protocol: string;
  listen_port: number | null;
  connection_status: string;
  last_heartbeat_at: string | null;
}

interface MappingRow {
  id: string;
  device_test_code: string;
  lab_test_id: string;
  multiplier: string;
  unit_override: string | null;
}

interface LabTestRow {
  id: string;
  test_code: string;
  name_en: string;
}

interface DeviceMsgRow {
  id: string;
  analyzer_id: string;
  parsed_sample_id: string | null;
  protocol_detected: string;
  parse_status: string;
  error_detail: string | null;
  retry_count: number;
  raw_payload: string;
}

export default function LisPage() {
  const { t } = useI18n();
  const [tab, setTab] = useState<"orders" | "devices">("orders");
  const [orders, setOrders] = useState<LabOrderRow[]>([]);
  const [analyzers, setAnalyzers] = useState<AnalyzerRow[]>([]);
  const [selectedAnalyzerId, setSelectedAnalyzerId] = useState("");
  const [mappings, setMappings] = useState<MappingRow[]>([]);
  const [tests, setTests] = useState<LabTestRow[]>([]);
  const [messages, setMessages] = useState<DeviceMsgRow[]>([]);
  const [report, setReport] = useState<any | null>(null);
  const [branding, setBranding] = useState<PublicBranding | null>(null);
  const [newDevCode, setNewDevCode] = useState("");
  const [newLabTestId, setNewLabTestId] = useState("");
  const [statusNote, setStatusNote] = useState("");

  const loadAll = async () => {
    try {
      const [b, o, az, ts, msgs] = await Promise.all([
        apiFetch<PublicBranding>("/core/settings/public", { skipAuth: true }),
        apiFetch<LabOrderRow[]>("/lis/orders"),
        apiFetch<AnalyzerRow[]>("/lis/analyzers"),
        apiFetch<LabTestRow[]>("/lis/tests"),
        apiFetch<DeviceMsgRow[]>("/lis/device-messages?limit=30"),
      ]);
      setBranding(b);
      setOrders(o);
      setAnalyzers(az);
      setTests(ts);
      setMessages(msgs);
      if (az.length > 0 && !selectedAnalyzerId) {
        setSelectedAnalyzerId(az[0].id);
      }
      if (ts.length > 0 && !newLabTestId) {
        setNewLabTestId(ts[0].id);
      }
    } catch (e) {
      setStatusNote(e instanceof Error ? e.message : "Failed to load LIS");
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  useEffect(() => {
    if (!selectedAnalyzerId) return;
    apiFetch<MappingRow[]>(`/lis/analyzers/${selectedAnalyzerId}/mappings`)
      .then(setMappings)
      .catch(() => {});
  }, [selectedAnalyzerId]);

  const addMapping = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedAnalyzerId || !newDevCode || !newLabTestId) return;
    const nextMappings = [
      ...mappings.map((m) => ({
        device_test_code: m.device_test_code,
        lab_test_id: m.lab_test_id,
        multiplier: m.multiplier,
      })),
      { device_test_code: newDevCode.trim(), lab_test_id: newLabTestId, multiplier: "1" },
    ];
    const saved = await apiFetch<MappingRow[]>(`/lis/analyzers/${selectedAnalyzerId}/mappings`, {
      method: "PUT",
      body: JSON.stringify(nextMappings),
    });
    setMappings(saved);
    setNewDevCode("");
    setStatusNote("Device test code mapping updated.");
  };

  const retryMessage = async (msgId: string) => {
    await apiFetch(`/lis/device-messages/${msgId}/retry`, { method: "POST" });
    await loadAll();
  };

  const openReport = async (orderId: string) => {
    const data = await apiFetch(`/lis/orders/${orderId}/report`);
    setReport(data);
  };

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="no-print flex flex-wrap items-center justify-between gap-3">
          <h1 className="text-xl font-bold text-slate-900">{t("lis")}</h1>
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => setTab("orders")}
              className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                tab === "orders" ? "bg-brand-600 text-white" : "bg-white text-slate-700 border"
              }`}
            >
              Lab Orders & Reports
            </button>
            <button
              type="button"
              onClick={() => setTab("devices")}
              className={`rounded-lg px-3 py-1.5 text-sm font-semibold ${
                tab === "devices" ? "bg-brand-600 text-white" : "bg-white text-slate-700 border"
              }`}
            >
              {t("deviceMapping")} & {t("rawMonitor")}
            </button>
          </div>
        </div>

        {statusNote && (
          <div className="no-print rounded-lg bg-brand-50 px-4 py-2 text-sm text-brand-900">
            {statusNote}
          </div>
        )}

        {tab === "orders" && (
          <div className="space-y-6">
            <div className="no-print rounded-xl border border-slate-200 bg-white p-5">
              <table className="w-full text-start text-sm">
                <thead>
                  <tr className="border-b text-slate-500">
                    <th className="py-2">Lab No</th>
                    <th className="py-2">Priority</th>
                    <th className="py-2">Status</th>
                    <th className="py-2">Actions</th>
                  </tr>
                </thead>
                <tbody>
                  {orders.map((o) => (
                    <tr key={o.id} className="border-b border-slate-100">
                      <td className="py-2 font-mono font-bold text-brand-700">{o.lab_no}</td>
                      <td className="py-2 uppercase">{o.priority}</td>
                      <td className="py-2">{o.status}</td>
                      <td className="py-2 flex gap-2">
                        <button
                          type="button"
                          onClick={() => openReport(o.id)}
                          className="rounded border px-2 py-1 text-xs hover:bg-slate-100"
                        >
                          View / {t("printA4")}
                        </button>
                      </td>
                    </tr>
                  ))}
                  {orders.length === 0 && (
                    <tr>
                      <td colSpan={4} className="py-6 text-center text-slate-400">
                        No lab orders yet.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>

            {report && (
              <div className="space-y-3">
                <div className="no-print flex justify-between">
                  <BarcodeLabel code={report.lab_no} title={report.patient.full_name_en} />
                  <button
                    type="button"
                    onClick={() => window.print()}
                    className="h-9 rounded-lg bg-slate-900 px-4 text-sm font-semibold text-white"
                  >
                    {t("printA4")}
                  </button>
                </div>
                <LabReportA4 branding={branding} report={report} />
              </div>
            )}
          </div>
        )}

        {tab === "devices" && (
          <div className="no-print grid gap-6 lg:grid-cols-2">
            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="font-bold text-slate-800">{t("deviceMapping")}</h2>
              <select
                value={selectedAnalyzerId}
                onChange={(e) => setSelectedAnalyzerId(e.target.value)}
                className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
              >
                {analyzers.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.name} ({a.protocol} · Port {a.listen_port || "Serial"} · {a.connection_status})
                  </option>
                ))}
              </select>

              <form onSubmit={addMapping} className="flex gap-2">
                <input
                  type="text"
                  placeholder="Device Code (e.g. WBC)"
                  value={newDevCode}
                  onChange={(e) => setNewDevCode(e.target.value)}
                  className="w-40 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                  required
                />
                <select
                  value={newLabTestId}
                  onChange={(e) => setNewLabTestId(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 px-3 py-1.5 text-sm"
                >
                  {tests.map((test) => (
                    <option key={test.id} value={test.id}>
                      {test.test_code} — {test.name_en}
                    </option>
                  ))}
                </select>
                <button
                  type="submit"
                  className="rounded-lg bg-brand-600 px-4 py-1.5 text-sm font-semibold text-white"
                >
                  Map
                </button>
              </form>

              <table className="w-full text-start text-xs">
                <thead>
                  <tr className="border-b text-slate-500">
                    <th className="py-1.5">Device Code</th>
                    <th className="py-1.5">HIS Test</th>
                    <th className="py-1.5">Multiplier</th>
                  </tr>
                </thead>
                <tbody>
                  {mappings.map((m) => (
                    <tr key={m.id} className="border-b border-slate-100">
                      <td className="py-1.5 font-mono font-bold">{m.device_test_code}</td>
                      <td className="py-1.5">
                        {tests.find((x) => x.id === m.lab_test_id)?.test_code || m.lab_test_id}
                      </td>
                      <td className="py-1.5">{m.multiplier}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-5">
              <h2 className="font-bold text-slate-800">{t("rawMonitor")}</h2>
              <div className="space-y-2 max-h-96 overflow-y-auto">
                {messages.map((m) => (
                  <div key={m.id} className="rounded-lg border border-slate-200 p-3 text-xs">
                    <div className="flex items-center justify-between">
                      <span className="font-mono font-bold">
                        {m.protocol_detected} · Sample: {m.parsed_sample_id || "—"}
                      </span>
                      <div className="flex items-center gap-2">
                        <span
                          className={`rounded px-2 py-0.5 font-bold ${
                            m.parse_status === "matched"
                              ? "bg-emerald-100 text-emerald-800"
                              : "bg-amber-100 text-amber-800"
                          }`}
                        >
                          {m.parse_status}
                        </span>
                        {m.parse_status !== "matched" && (
                          <button
                            type="button"
                            onClick={() => retryMessage(m.id)}
                            className="rounded bg-brand-600 px-2 py-0.5 text-white"
                          >
                            {t("retry")}
                          </button>
                        )}
                      </div>
                    </div>
                    {m.error_detail && <div className="mt-1 text-rose-600">{m.error_detail}</div>}
                    <pre className="mt-2 overflow-x-auto rounded bg-slate-900 p-2 text-[10px] text-slate-100">
                      {m.raw_payload}
                    </pre>
                  </div>
                ))}
              </div>
            </div>
          </div>
        )}
      </div>
    </AppShell>
  );
}
