"use client";

import React, { createContext, useContext, useEffect, useState } from "react";

export type Locale = "ar" | "en";

const MESSAGES = {
  en: {
    brandHis: "Saitech HIS",
    brandPharmacy: "Saitech Pharmacy",
    brandAccountant: "Accountant",
    loginTitle: "Sign in to Workspace",
    username: "Username",
    password: "Password",
    signIn: "Sign In",
    logout: "Sign Out",
    dashboard: "Dashboard",
    reception: "Reception & EMR",
    physician: "Physician Desktop",
    inpatient: "Inpatient & MAR",
    ot: "Operating Theatre",
    lis: "Lab LIS & Devices",
    pharmacyPos: "Pharmacy POS",
    pharmacyInv: "Inventory & FEFO",
    accountant: "Accountant GL",
    hr: "HR & Payroll",
    admin: "System & White-Label",
    languageToggle: "العربية (RTL)",
    newPatient: "New Patient (F2)",
    barcodeFocus: "Scan / Search (F4)",
    checkout: "Checkout / Pay (F9)",
    printReceipt: "Print Receipt (F10)",
    mrn: "MRN",
    patientName: "Patient Name",
    phone: "Phone",
    save: "Save",
    cancel: "Cancel",
    printA4: "Print A4 Report",
    print80mm: "Print 80mm Receipt",
    printBarcode: "Print Barcode",
    deviceMapping: "Device Test Mapping",
    rawMonitor: "Raw Frame Monitor",
    retry: "Retry",
    trialBalance: "Trial Balance",
    incomeStatement: "Income Statement (P&L)",
    balanceSheet: "Balance Sheet",
  },
  ar: {
    brandHis: "سايتك HIS",
    brandPharmacy: "صيدلية سايتك",
    brandAccountant: "المحاسب",
    loginTitle: "تسجيل الدخول إلى النظام",
    username: "اسم المستخدم",
    password: "كلمة المرور",
    signIn: "دخول",
    logout: "تسجيل الخروج",
    dashboard: "لوحة التحكم",
    reception: "الاستقبال والملف الطبي",
    physician: "مكتب الطبيب",
    inpatient: "التنويم والتمريض",
    ot: "غرف العمليات",
    lis: "المختبر وربط الأجهزة",
    pharmacyPos: "نقطة بيع الصيدلية",
    pharmacyInv: "المخزون والصلاحية FEFO",
    accountant: "المحاسب العام",
    hr: "الموارد البشرية والرواتب",
    admin: "الإعدادات والهوية",
    languageToggle: "English (LTR)",
    newPatient: "مريض جديد (F2)",
    barcodeFocus: "بحث / باركود (F4)",
    checkout: "تحصيل / حفظ (F9)",
    printReceipt: "طباعة الإيصال (F10)",
    mrn: "رقم الملف",
    patientName: "اسم المريض",
    phone: "الجوال",
    save: "حفظ",
    cancel: "إلغاء",
    printA4: "طباعة تقرير A4",
    print80mm: "طباعة إيصال 80mm",
    printBarcode: "طباعة ملصق باركود",
    deviceMapping: "ربط أكواد الأجهزة",
    rawMonitor: "مراقبة الرسائل الخام",
    retry: "إعادة المحاولة",
    trialBalance: "ميزان المراجعة",
    incomeStatement: "قائمة الدخل",
    balanceSheet: "الميزانية العمومية",
  },
} as const;

export type TranslationKey = keyof typeof MESSAGES.en;

interface I18nContextValue {
  locale: Locale;
  dir: "rtl" | "ltr";
  setLocale: (loc: Locale) => void;
  toggleLocale: () => void;
  t: (key: TranslationKey) => string;
}

const I18nContext = createContext<I18nContextValue | null>(null);

export function I18nProvider({
  children,
  initialLocale = "ar",
}: {
  children: React.ReactNode;
  initialLocale?: Locale;
}) {
  const [locale, setLocaleState] = useState<Locale>(initialLocale);

  useEffect(() => {
    const saved = window.localStorage.getItem("saitech_locale") as Locale | null;
    if (saved === "ar" || saved === "en") {
      setLocaleState(saved);
    }
  }, []);

  useEffect(() => {
    document.documentElement.lang = locale;
    document.documentElement.dir = locale === "ar" ? "rtl" : "ltr";
    window.localStorage.setItem("saitech_locale", locale);
  }, [locale]);

  const value: I18nContextValue = {
    locale,
    dir: locale === "ar" ? "rtl" : "ltr",
    setLocale: setLocaleState,
    toggleLocale: () => setLocaleState((prev) => (prev === "ar" ? "en" : "ar")),
    t: (key) => MESSAGES[locale][key],
  };

  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>;
}

export function useI18n(): I18nContextValue {
  const ctx = useContext(I18nContext);
  if (!ctx) throw new Error("useI18n must be used inside I18nProvider");
  return ctx;
}
