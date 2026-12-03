import React, { useEffect, useRef, useState } from "react";
import {
  AlertCircle,
  Bell,
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Cpu,
  Database,
  FileCheck2,
  FileText,
  Landmark,
  Lock,
  LogOut,
  MapPin,
  MonitorSmartphone,
  Shield,
  ShieldCheck,
  XCircle,
} from "lucide-react";
import { DeviceModeSwitcher } from "../components/DeviceModeSwitcher";
import { LanguageSelector } from "../components/LanguageSelector";
import { useAuth } from "../context/AuthContext";
import { useDeviceMode } from "../context/DeviceModeContext";
import { useLanguage } from "../context/LanguageContext";
import { api } from "../services/api";

export interface OptionalPermissionsState {
  bank_mfs_connection_allowed: boolean;
  device_security_monitoring_allowed: boolean;
  notification_access_allowed: boolean;
  location_access_allowed: boolean;
  transaction_analysis_allowed: boolean;
}

export const AGREEMENT_SECTIONS_KEYS = [
  { id: "terms", titleKey: "agr_sec_terms_title", bodyKey: "agr_sec_terms_body", icon: FileText },
  { id: "privacy", titleKey: "agr_sec_privacy_title", bodyKey: "agr_sec_privacy_body", icon: Lock },
  { id: "collection", titleKey: "agr_sec_data_collection_title", bodyKey: "agr_sec_data_collection_body", icon: Database },
  { id: "bank_mfs", titleKey: "agr_sec_bank_mfs_title", bodyKey: "agr_sec_bank_mfs_body", icon: Landmark },
  { id: "device", titleKey: "agr_sec_device_title", bodyKey: "agr_sec_device_title_body", icon: MonitorSmartphone },
  { id: "notif", titleKey: "agr_sec_notif_title", bodyKey: "agr_sec_notif_body", icon: Bell },
  { id: "monitoring", titleKey: "agr_sec_monitoring_title", bodyKey: "agr_sec_monitoring_body", icon: Shield },
  { id: "storage", titleKey: "agr_sec_storage_title", bodyKey: "agr_sec_storage_body", icon: Database },
  { id: "third_party", titleKey: "agr_sec_third_party_title", bodyKey: "agr_sec_third_party_body", icon: Cpu },
  { id: "withdrawal", titleKey: "agr_sec_withdrawal_title", bodyKey: "agr_sec_withdrawal_body", icon: FileCheck2 },
] as const;

export const OPTIONAL_PERMISSION_CARDS = [
  {
    key: "bank_mfs_connection_allowed" as const,
    titleKey: "agr_perm_bank_title",
    descKey: "agr_perm_bank_desc",
    icon: Landmark,
  },
  {
    key: "device_security_monitoring_allowed" as const,
    titleKey: "agr_perm_device_title",
    descKey: "agr_perm_device_desc",
    icon: MonitorSmartphone,
  },
  {
    key: "notification_access_allowed" as const,
    titleKey: "agr_perm_notif_title",
    descKey: "agr_perm_notif_desc",
    icon: Bell,
  },
  {
    key: "location_access_allowed" as const,
    titleKey: "agr_perm_location_title",
    descKey: "agr_perm_location_desc",
    icon: MapPin,
  },
  {
    key: "transaction_analysis_allowed" as const,
    titleKey: "agr_perm_tx_title",
    descKey: "agr_perm_tx_desc",
    icon: Cpu,
  },
] as const;

export const UserAgreementPage: React.FC = () => {
  const { user, refreshUser, logout } = useAuth();
  const { isPhoneMode } = useDeviceMode();
  const { t, lang, dir } = useLanguage();

  const [expandedIds, setExpandedIds] = useState<Record<string, boolean>>({
    terms: true,
    privacy: true,
    bank_mfs: true,
    device: true,
  });

  // Optional permissions default to false (never auto-enabled without explicit user choice)
  const [permissions, setPermissions] = useState<OptionalPermissionsState>({
    bank_mfs_connection_allowed: false,
    device_security_monitoring_allowed: false,
    notification_access_allowed: false,
    location_access_allowed: false,
    transaction_analysis_allowed: false,
  });

  // Mandatory confirmations
  const [chkTerms, setChkTerms] = useState(false);
  const [chkPrivacy, setChkPrivacy] = useState(false);
  const [chkData, setChkData] = useState(false);

  const [versionUpdateRequired, setVersionUpdateRequired] = useState(false);
  const [agreementVersion, setAgreementVersion] = useState(user?.agreement_version || "1.0.0");
  const [policyVersion, setPolicyVersion] = useState(user?.policy_version || "2026.11");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const agreementScrollRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    api
      .request<any>("/api/v1/consents/me")
      .then((data) => {
        if (data?.current_agreement_version) setAgreementVersion(data.current_agreement_version);
        if (data?.current_policy_version) setPolicyVersion(data.current_policy_version);
        if (data?.version_update_required) setVersionUpdateRequired(true);
        if (data?.permissions) {
          setPermissions({
            bank_mfs_connection_allowed: Boolean(data.permissions.bank_mfs_connection_allowed),
            device_security_monitoring_allowed: Boolean(data.permissions.device_security_monitoring_allowed),
            notification_access_allowed: Boolean(data.permissions.notification_access_allowed),
            location_access_allowed: Boolean(data.permissions.location_access_allowed),
            transaction_analysis_allowed: Boolean(data.permissions.transaction_analysis_allowed),
          });
        }
      })
      .catch(() => null);
  }, []);

  const toggleSection = (id: string) => {
    setExpandedIds((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const setAllExpanded = (open: boolean) => {
    const next: Record<string, boolean> = {};
    for (const s of AGREEMENT_SECTIONS_KEYS) {
      next[s.id] = open;
    }
    setExpandedIds(next);
  };

  const setPermissionChoice = async (
    key: keyof OptionalPermissionsState,
    allowed: boolean
  ) => {
    setPermissions((prev) => ({ ...prev, [key]: allowed }));

    // If user explicitly allows browser notifications and the browser supports the Notification API,
    // request browser permission cleanly without blocking if unsupported or denied.
    if (
      key === "notification_access_allowed" &&
      allowed &&
      typeof window !== "undefined" &&
      "Notification" in window &&
      Notification.permission === "default"
    ) {
      try {
        await Notification.requestPermission();
      } catch {
        // Ignore browser notification prompt errors
      }
    }
  };

  const handleReviewAgreements = () => {
    setAllExpanded(true);
    agreementScrollRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  const handleAcceptAndContinue = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    if (!chkTerms || !chkPrivacy || !chkData) {
      setError(t("agr_err_mandatory"));
      return;
    }

    setSubmitting(true);
    try {
      await api.request("/api/v1/consents/accept", {
        method: "POST",
        body: JSON.stringify({
          mandatory_terms_accepted: chkTerms,
          privacy_policy_acknowledged: chkPrivacy,
          data_processing_understood: chkData,
          bank_mfs_connection_allowed: permissions.bank_mfs_connection_allowed,
          notification_access_allowed: permissions.notification_access_allowed,
          device_security_monitoring_allowed: permissions.device_security_monitoring_allowed,
          location_access_allowed: permissions.location_access_allowed,
          transaction_analysis_allowed: permissions.transaction_analysis_allowed,
          selected_language: lang,
          agreement_version: agreementVersion,
          policy_version: policyVersion,
        }),
      });
      await refreshUser();
    } catch (err: any) {
      setError(err.message || t("agr_err_mandatory"));
    } finally {
      setSubmitting(false);
    }
  };

  const handleDeclineAndLogout = async () => {
    setSubmitting(true);
    try {
      await api.request("/api/v1/consents/decline", { method: "POST" });
    } catch {
      // Proceed to logout even if request fails
    } finally {
      await logout();
    }
  };

  const allExpanded = AGREEMENT_SECTIONS_KEYS.every((s) => expandedIds[s.id]);

  return (
    <div
      dir={dir}
      className={`min-h-screen bg-[#060913] text-slate-100 flex flex-col justify-between transition-[max-width] duration-200 motion-reduce:transition-none ${
        isPhoneMode
          ? "w-full max-w-[430px] mx-auto md:border-x md:border-[#231d42] md:shadow-[0_0_80px_rgba(124,58,237,0.16)]"
          : "min-w-[1024px] lg:min-w-0 w-full"
      }`}
    >
      {/* Top Bar */}
      <header className="sticky top-0 z-30 border-b border-[#18223a] bg-[#080d1a]/95 backdrop-blur px-4 sm:px-8 py-3.5 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="w-10 h-10 rounded-xl bg-[#2e2259] border border-[#5b43b8]/50 flex items-center justify-center shrink-0">
            <Cpu className="w-5 h-5 text-[#a78bfa]" />
          </div>
          <div>
            <div className="text-sm font-bold text-white tracking-tight">
              FinSphere AI – FraudShield
            </div>
            <div className="text-[11px] text-purple-300 font-medium">
              {t("agr_badge")}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2.5">
          <DeviceModeSwitcher compact={isPhoneMode} />
          <LanguageSelector compact={isPhoneMode} />
          {user && !isPhoneMode && (
            <span className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-[#0d1426] border border-[#1f2c4a] text-xs text-slate-300 font-mono">
              {user.email}
            </span>
          )}
        </div>
      </header>

      {/* Main Content */}
      <main className="max-w-5xl w-full mx-auto px-4 sm:px-6 py-6 sm:py-8 space-y-6">
        {/* Welcome Hero Banner */}
        <div className="rounded-2xl bg-gradient-to-br from-[#131b33] via-[#0d1324] to-[#090e1c] border border-[#243256] p-5 sm:p-7 shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-purple-500/15 border border-purple-400/40 text-[11px] font-bold text-purple-300 uppercase tracking-wider">
              <ShieldCheck className="w-3.5 h-3.5 text-emerald-400" />
              <span>{t("agr_badge")}</span>
            </span>

            <div className="flex items-center gap-2 text-[11px] font-mono text-slate-400">
              <span className="px-2.5 py-0.5 rounded bg-[#080d1a] border border-[#1d2842]">
                {t("agr_version_label")}: <strong className="text-amber-300">v{agreementVersion}</strong>
              </span>
              <span className="px-2.5 py-0.5 rounded bg-[#080d1a] border border-[#1d2842]">
                {t("agr_policy_version_label")}: <strong className="text-purple-300">{policyVersion}</strong>
              </span>
            </div>
          </div>

          <h1 className="text-xl sm:text-2xl font-extrabold text-white tracking-tight">
            {t("agr_title")}
          </h1>
          <p className="text-xs sm:text-sm text-slate-300 mt-2 leading-relaxed">
            {t("agr_welcome")}
          </p>

          {versionUpdateRequired && (
            <div className="mt-4 p-3 rounded-xl bg-amber-500/10 border border-amber-400/40 text-xs text-amber-200 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0 text-amber-400" />
              <span>{t("agr_version_notice")}</span>
            </div>
          )}
        </div>

        {/* 1. Scrollable & Expandable Agreement Sections */}
        <section
          ref={agreementScrollRef}
          className="rounded-2xl bg-[#0d1322] border border-[#1d2842] p-5 sm:p-6 space-y-4"
        >
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <h2 className="text-base sm:text-lg font-bold text-white">
                {t("agr_mandatory_section_title")}
              </h2>
              <p className="text-xs text-slate-400 mt-0.5">
                {t("agr_mandatory_section_sub")}
              </p>
            </div>
            <button
              type="button"
              onClick={() => setAllExpanded(!allExpanded)}
              className="px-3 py-1.5 rounded-lg bg-[#151e34] hover:bg-[#1c2846] border border-[#263559] text-xs font-semibold text-purple-300 transition-colors"
            >
              {allExpanded ? t("agr_collapse_all") : t("agr_expand_all")}
            </button>
          </div>

          <div className="max-h-[420px] overflow-y-auto pr-1 space-y-2.5">
            {AGREEMENT_SECTIONS_KEYS.map((sec) => {
              const Icon = sec.icon;
              const isOpen = Boolean(expandedIds[sec.id]);
              return (
                <div
                  key={sec.id}
                  className="rounded-xl bg-[#080d1a] border border-[#1a243d] overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => toggleSection(sec.id)}
                    className="w-full px-4 py-3 flex items-center justify-between gap-3 text-start hover:bg-[#0c1326] transition-colors"
                  >
                    <div className="flex items-center gap-2.5">
                      <Icon className="w-4 h-4 text-purple-400 shrink-0" />
                      <span className="text-xs sm:text-sm font-semibold text-white">
                        {t(sec.titleKey)}
                      </span>
                    </div>
                    {isOpen ? (
                      <ChevronUp className="w-4 h-4 text-slate-400 shrink-0" />
                    ) : (
                      <ChevronDown className="w-4 h-4 text-slate-400 shrink-0" />
                    )}
                  </button>
                  {isOpen && (
                    <div className="px-4 pb-3.5 pt-1 text-xs text-slate-300 leading-relaxed border-t border-[#141c30]">
                      {t(sec.bodyKey)}
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        </section>

        {/* 2. Individual Optional Feature Permission Controls */}
        <section className="rounded-2xl bg-[#0d1322] border border-[#1d2842] p-5 sm:p-6 space-y-4">
          <div>
            <h2 className="text-base sm:text-lg font-bold text-white">
              {t("agr_perm_section_title")}
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              {t("agr_perm_section_sub")}
            </p>
          </div>

          <div className="grid grid-cols-1 gap-3">
            {OPTIONAL_PERMISSION_CARDS.map((card) => {
              const Icon = card.icon;
              const isAllowed = permissions[card.key];
              return (
                <div
                  key={card.key}
                  className={`rounded-xl p-4 border transition-all ${
                    isAllowed
                      ? "bg-emerald-950/15 border-emerald-500/40"
                      : "bg-[#080d1a] border-[#1a243d]"
                  }`}
                >
                  <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div className="space-y-1 flex-1">
                      <div className="flex flex-wrap items-center gap-2">
                        <Icon
                          className={`w-4 h-4 shrink-0 ${
                            isAllowed ? "text-emerald-400" : "text-purple-400"
                          }`}
                        />
                        <span className="text-xs sm:text-sm font-bold text-white">
                          {t(card.titleKey)}
                        </span>
                        <span className="px-2 py-0.5 rounded-full bg-purple-500/15 border border-purple-500/30 text-[10px] font-semibold text-purple-300">
                          {t("agr_perm_optional_badge")}
                        </span>
                      </div>
                      <p className="text-xs text-slate-300 leading-relaxed">
                        {t(card.descKey)}
                      </p>
                    </div>

                    {/* Independent Allow / Decline Toggle Buttons */}
                    <div className="flex items-center gap-2 shrink-0">
                      <button
                        type="button"
                        onClick={() => setPermissionChoice(card.key, true)}
                        className={`px-3.5 py-2 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 transition-all ${
                          isAllowed
                            ? "bg-emerald-600 text-white shadow-[0_0_16px_rgba(16,185,129,0.4)]"
                            : "bg-[#11192e] text-slate-300 hover:text-white border border-[#223052]"
                        }`}
                      >
                        <CheckCircle2 className="w-3.5 h-3.5" />
                        <span>{t("agr_perm_allow")}</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setPermissionChoice(card.key, false)}
                        className={`px-3.5 py-2 rounded-lg text-xs font-bold inline-flex items-center gap-1.5 transition-all ${
                          !isAllowed
                            ? "bg-slate-700/80 text-white border border-slate-500/50"
                            : "bg-[#11192e] text-slate-400 hover:text-white border border-[#223052]"
                        }`}
                      >
                        <XCircle className="w-3.5 h-3.5" />
                        <span>{t("agr_perm_decline")}</span>
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
        </section>

        {/* 3. Mandatory Agreement Confirmation & Actions */}
        <form
          onSubmit={handleAcceptAndContinue}
          className="rounded-2xl bg-[#0d1322] border border-[#283659] p-5 sm:p-6 space-y-4"
        >
          <div>
            <h2 className="text-base sm:text-lg font-bold text-white">
              {t("agr_mand_box_title")}
            </h2>
            <p className="text-xs text-slate-400 mt-0.5">
              {t("agr_mand_box_sub")}
            </p>
          </div>

          {error && (
            <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center gap-2">
              <AlertCircle className="w-4 h-4 shrink-0" />
              <span>{error}</span>
            </div>
          )}

          <div className="space-y-2.5">
            <label className="flex items-start gap-3 p-3 rounded-xl bg-[#080d1a] border border-[#1a243d] cursor-pointer hover:border-purple-500/40">
              <input
                type="checkbox"
                checked={chkTerms}
                onChange={(e) => setChkTerms(e.target.checked)}
                className="mt-0.5 accent-emerald-500 w-4 h-4 shrink-0"
              />
              <span className="text-xs sm:text-sm text-slate-200 font-medium">
                {t("agr_chk_terms")}
              </span>
            </label>

            <label className="flex items-start gap-3 p-3 rounded-xl bg-[#080d1a] border border-[#1a243d] cursor-pointer hover:border-purple-500/40">
              <input
                type="checkbox"
                checked={chkPrivacy}
                onChange={(e) => setChkPrivacy(e.target.checked)}
                className="mt-0.5 accent-emerald-500 w-4 h-4 shrink-0"
              />
              <span className="text-xs sm:text-sm text-slate-200 font-medium">
                {t("agr_chk_privacy")}
              </span>
            </label>

            <label className="flex items-start gap-3 p-3 rounded-xl bg-[#080d1a] border border-[#1a243d] cursor-pointer hover:border-purple-500/40">
              <input
                type="checkbox"
                checked={chkData}
                onChange={(e) => setChkData(e.target.checked)}
                className="mt-0.5 accent-emerald-500 w-4 h-4 shrink-0"
              />
              <span className="text-xs sm:text-sm text-slate-200 font-medium">
                {t("agr_chk_data")}
              </span>
            </label>
          </div>

          <div className="pt-2 flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-3">
            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-2.5">
              <button
                type="button"
                disabled={submitting}
                onClick={handleDeclineAndLogout}
                className="px-4 py-2.5 rounded-xl bg-red-600/20 hover:bg-red-600/30 border border-red-500/40 text-red-200 text-xs font-bold inline-flex items-center justify-center gap-2 transition-colors"
              >
                <LogOut className="w-4 h-4" />
                <span>{t("agr_btn_decline")}</span>
              </button>

              <button
                type="button"
                onClick={handleReviewAgreements}
                className="px-4 py-2.5 rounded-xl bg-[#131c33] hover:bg-[#1a2645] border border-[#263761] text-slate-200 text-xs font-semibold inline-flex items-center justify-center gap-2 transition-colors"
              >
                <FileText className="w-4 h-4 text-purple-400" />
                <span>{t("agr_btn_review")}</span>
              </button>
            </div>

            <button
              type="submit"
              disabled={submitting || !chkTerms || !chkPrivacy || !chkData}
              className="px-6 py-3 rounded-xl bg-gradient-to-r from-emerald-600 via-teal-600 to-emerald-600 hover:from-emerald-500 hover:to-teal-500 disabled:opacity-50 text-white text-xs sm:text-sm font-bold inline-flex items-center justify-center gap-2 shadow-[0_0_24px_rgba(16,185,129,0.35)] transition-all"
            >
              <ShieldCheck className="w-4 h-4" />
              <span>{submitting ? t("agr_saving") : t("agr_btn_accept")}</span>
            </button>
          </div>
        </form>
      </main>

      <footer className="border-t border-[#131b2e] py-4 px-6 text-center text-[11px] text-slate-500">
        FinSphere AI – FraudShield • Developed By Team GlitchCraft
      </footer>
    </div>
  );
};
