"use client";

import React, { useEffect, useState } from "react";
import { AppShell } from "@/components/layout/AppShell";
import { PublicBranding, UserProfile, apiFetch, setAuthTokens } from "@/lib/api";
import { useI18n } from "@/lib/i18n";

export default function HomePage() {
  const { t, locale } = useI18n();
  const [branding, setBranding] = useState<PublicBranding | null>(null);
  const [profile, setProfile] = useState<UserProfile | null>(null);
  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  const loadSession = async () => {
    setLoading(true);
    try {
      const b = await apiFetch<PublicBranding>("/core/settings/public", { skipAuth: true });
      setBranding(b);
    } catch {
      // Backend might not be reachable in static preview
    }
    try {
      const me = await apiFetch<UserProfile>("/auth/me");
      setProfile(me);
    } catch {
      setProfile(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadSession();
  }, []);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setError("");
    try {
      const tokens = await apiFetch<{ access_token: string; refresh_token: string }>(
        "/auth/login",
        {
          method: "POST",
          skipAuth: true,
          body: JSON.stringify({ username, password }),
        }
      );
      setAuthTokens(tokens.access_token, tokens.refresh_token);
      await loadSession();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Login failed");
    }
  };

  if (loading) {
    return (
      <div className="flex min-h-screen items-center justify-center bg-slate-50 text-slate-600">
        Loading Saitech Suite...
      </div>
    );
  }

  if (!profile) {
    const title =
      branding?.app_mode === "pharmacy"
        ? locale === "ar"
          ? branding.pharmacy_brand_ar
          : branding.pharmacy_brand_en
        : locale === "ar"
          ? branding?.hospital_name_ar || t("brandHis")
          : branding?.hospital_name_en || t("brandHis");

    return (
      <div className="flex min-h-screen items-center justify-center bg-gradient-to-br from-brand-50 to-slate-100 p-4">
        <form
          onSubmit={handleLogin}
          className="w-full max-w-md space-y-5 rounded-2xl border border-slate-200 bg-white p-8 shadow-lg"
        >
          <div className="text-center">
            <h1 className="text-2xl font-bold text-slate-900">{title}</h1>
            <p className="mt-1 text-sm text-slate-500">{t("loginTitle")}</p>
          </div>
          {error && (
            <div className="rounded-lg border border-rose-200 bg-rose-50 p-3 text-sm text-rose-700">
              {error}
            </div>
          )}
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">{t("username")}</label>
            <input
              type="text"
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none"
              required
            />
          </div>
          <div>
            <label className="mb-1 block text-sm font-medium text-slate-700">{t("password")}</label>
            <input
              type="password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-brand-600 focus:outline-none"
              required
            />
          </div>
          <button
            type="submit"
            className="w-full rounded-lg bg-brand-600 py-2.5 text-sm font-semibold text-white hover:bg-brand-700"
          >
            {t("signIn")}
          </button>
        </form>
      </div>
    );
  }

  return (
    <AppShell>
      <div className="space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">
              {locale === "ar" ? profile.branding.hospital_name_ar : profile.branding.hospital_name_en}
            </h1>
            <p className="text-sm text-slate-500">
              {locale === "ar" ? profile.user.full_name_ar : profile.user.full_name_en} ·{" "}
              {profile.roles.join(", ")}
            </p>
          </div>
          <span className="rounded-full bg-brand-100 px-3 py-1 text-xs font-bold uppercase text-brand-800">
            Mode: {profile.branding.app_mode} · {profile.branding.currency_code}
          </span>
        </div>

        <div className="grid gap-4 md:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-xs font-semibold uppercase text-slate-500">Clinical & LIS</div>
            <div className="mt-2 text-lg font-bold text-slate-900">
              {profile.branding.app_mode === "his" ? "Active (Full HIS Suite)" : "Standalone Pharmacy"}
            </div>
            <div className="mt-2 text-xs text-slate-500">
              Locations Assigned: {profile.locations.length || "All (Superuser)"}
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-xs font-semibold uppercase text-slate-500">
              {locale === "ar" ? profile.branding.pharmacy_brand_ar : profile.branding.pharmacy_brand_en}
            </div>
            <div className="mt-2 text-lg font-bold text-emerald-700">FEFO Batch Control</div>
            <div className="mt-2 text-xs text-slate-500">
              Hotkeys: F2 New · F4 Barcode · F9 Checkout · F10 Print 80mm
            </div>
          </div>

          <div className="rounded-xl border border-slate-200 bg-white p-5">
            <div className="text-xs font-semibold uppercase text-slate-500">
              {locale === "ar" ? profile.branding.accountant_brand_ar : profile.branding.accountant_brand_en}
            </div>
            <div className="mt-2 text-lg font-bold text-brand-700">Real-Time Auto-Posting GL</div>
            <div className="mt-2 text-xs text-slate-500">
              Departmental Cost Centers · Trial Balance · P&L · Balance Sheet
            </div>
          </div>
        </div>
      </div>
    </AppShell>
  );
}
