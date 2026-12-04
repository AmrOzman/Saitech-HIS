"use client";

export interface PublicBranding {
  hospital_name_en: string;
  hospital_name_ar: string;
  pharmacy_brand_en: string;
  pharmacy_brand_ar: string;
  accountant_brand_en: string;
  accountant_brand_ar: string;
  logo_path: string | null;
  currency_code: string;
  currency_symbol: string;
  currency_decimals: number;
  default_locale: "ar" | "en";
  app_mode: "his" | "pharmacy";
  enabled_modules: Record<string, boolean>;
}

export interface UserProfile {
  user: {
    id: string;
    username: string;
    full_name_en: string;
    full_name_ar: string;
    locale: "ar" | "en";
    is_superuser: boolean;
    default_branch_id: string | null;
  };
  roles: string[];
  permissions: string[];
  locations: Array<{
    id: string;
    location_id: string;
    is_default: boolean;
    can_view: boolean;
    can_transact: boolean;
  }>;
  branding: PublicBranding;
}

const API_BASE = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000/api/v1";

function getAccessToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("saitech_access_token");
}

function getRefreshToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.localStorage.getItem("saitech_refresh_token");
}

export function setAuthTokens(access: string, refresh: string): void {
  window.localStorage.setItem("saitech_access_token", access);
  window.localStorage.setItem("saitech_refresh_token", refresh);
}

export function clearAuthTokens(): void {
  window.localStorage.removeItem("saitech_access_token");
  window.localStorage.removeItem("saitech_refresh_token");
}

async function tryRefresh(): Promise<boolean> {
  const refresh = getRefreshToken();
  if (!refresh) return false;
  const res = await fetch(`${API_BASE}/auth/refresh`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ refresh_token: refresh }),
  });
  if (!res.ok) {
    clearAuthTokens();
    return false;
  }
  const data = await res.json();
  setAuthTokens(data.access_token, data.refresh_token);
  return true;
}

export async function apiFetch<T>(
  path: string,
  options: RequestInit & { skipAuth?: boolean } = {}
): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (!headers.has("Content-Type") && options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  if (!options.skipAuth) {
    const token = getAccessToken();
    if (token) headers.set("Authorization", `Bearer ${token}`);
  }

  let res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (res.status === 401 && !options.skipAuth && (await tryRefresh())) {
    const retryToken = getAccessToken();
    if (retryToken) headers.set("Authorization", `Bearer ${retryToken}`);
    res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  }

  if (!res.ok) {
    const errBody = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(errBody.detail || `API Error ${res.status}`);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}
