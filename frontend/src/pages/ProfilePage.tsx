import React, { useEffect, useRef, useState } from "react";
import {
  Bell,
  Calendar,
  Camera,
  CheckCircle2,
  Download,
  Edit3,
  FileText,
  Globe,
  History,
  KeyRound,
  Mail,
  MapPin,
  Phone,
  RotateCcw,
  ShieldAlert,
  ShieldCheck,
  Trash2,
  UserCheck,
  XCircle,
} from "lucide-react";
import { useSearchParams } from "react-router-dom";
import { ProfilePhotoModal } from "../components/ProfilePhotoModal";
import { UserAvatar } from "../components/UserAvatar";
import { AuthUser, useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { LangCode, SUPPORTED_LANGUAGES } from "../i18n/translations";
import { api } from "../services/api";
import { formatLocalDateTime } from "../utils/dateTime";
import {
  AGREEMENT_SECTIONS_KEYS,
  OPTIONAL_PERMISSION_CARDS,
  OptionalPermissionsState,
} from "./UserAgreementPage";

export const ProfilePage: React.FC = () => {
  const { user, refreshUser, updateUserLocal, logout } = useAuth();
  const { t, lang, setLanguage, formatDate } = useLanguage();
  const [searchParams, setSearchParams] = useSearchParams();

  const editSectionRef = useRef<HTMLFormElement | null>(null);
  const settingsSectionRef = useRef<HTMLDivElement | null>(null);
  const privacySectionRef = useRef<HTMLDivElement | null>(null);
  const fullNameInputRef = useRef<HTMLInputElement | null>(null);

  const [photoModalOpen, setPhotoModalOpen] = useState(false);

  const [fullName, setFullName] = useState(user?.full_name || "");
  const [phone, setPhone] = useState(user?.phone_number || "");
  const [country, setCountry] = useState(user?.country || "Bangladesh");
  const [prefLang, setPrefLang] = useState<LangCode>((user?.preferred_language as LangCode) || lang);

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmNewPassword, setConfirmNewPassword] = useState("");

  const [deletePassword, setDeletePassword] = useState("");
  const [prefs, setPrefs] = useState<Record<string, boolean> | null>(null);
  const [consentInfo, setConsentInfo] = useState<any | null>(null);
  const [permissions, setPermissions] = useState<OptionalPermissionsState>({
    bank_mfs_connection_allowed: false,
    device_security_monitoring_allowed: false,
    notification_access_allowed: false,
    location_access_allowed: false,
    transaction_analysis_allowed: false,
  });
  const [consentHistory, setConsentHistory] = useState<any[]>([]);
  const [showFullAgreements, setShowFullAgreements] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const loadConsentData = () => {
    api
      .request<any>("/api/v1/consents/me")
      .then((data) => {
        setConsentInfo(data);
        if (data?.permissions) {
          setPermissions({
            bank_mfs_connection_allowed: Boolean(data.permissions.bank_mfs_connection_allowed),
            device_security_monitoring_allowed: Boolean(
              data.permissions.device_security_monitoring_allowed
            ),
            notification_access_allowed: Boolean(data.permissions.notification_access_allowed),
            location_access_allowed: Boolean(data.permissions.location_access_allowed),
            transaction_analysis_allowed: Boolean(data.permissions.transaction_analysis_allowed),
          });
        }
      })
      .catch(() => null);

    api
      .request<any[]>("/api/v1/consents/history")
      .then((items) => setConsentHistory(items || []))
      .catch(() => null);
  };

  useEffect(() => {
    if (user) {
      setFullName(user.full_name || "");
      setPhone(user.phone_number || "");
      setCountry(user.country || "Bangladesh");
      setPrefLang((user.preferred_language as LangCode) || lang);
    }
    api
      .request<Record<string, boolean>>("/api/v1/notifications/preferences")
      .then(setPrefs)
      .catch(() => null);
    loadConsentData();
  }, [user]);

  useEffect(() => {
    const action = searchParams.get("action");
    if (!action) return;
    if (action === "photo") {
      setPhotoModalOpen(true);
    } else if (action === "edit") {
      editSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
      window.setTimeout(() => fullNameInputRef.current?.focus(), 200);
    } else if (action === "settings") {
      settingsSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    } else if (action === "privacy") {
      privacySectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
    }
    const next = new URLSearchParams(searchParams);
    next.delete("action");
    setSearchParams(next, { replace: true });
  }, [searchParams, setSearchParams]);

  const handleQuickRemovePhoto = async () => {
    setError(null);
    setNotice(null);
    try {
      const res = await api.request<{ message: string; user: AuthUser }>(
        "/api/v1/auth/profile-picture",
        { method: "DELETE" }
      );
      if (res?.user) {
        updateUserLocal(res.user);
      }
      setNotice(res?.message || "Profile picture removed.");
    } catch (err: any) {
      setError(err.message || "Failed to remove profile picture.");
    }
  };

  const handleSaveProfile = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    try {
      await api.request("/api/v1/auth/profile", {
        method: "PATCH",
        body: JSON.stringify({
          full_name: fullName,
          phone_number: phone,
          country,
          preferred_language: prefLang,
        }),
      });
      await setLanguage(prefLang, false);
      await refreshUser();
      setNotice("Profile and language preferences saved.");
    } catch (err: any) {
      setError(err.message || "Failed to update profile.");
    }
  };

  const handleChangePassword = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setNotice(null);
    if (newPassword !== confirmNewPassword) {
      setError("New password and confirm password do not match.");
      return;
    }
    try {
      await api.request("/api/v1/auth/change-password", {
        method: "POST",
        body: JSON.stringify({
          current_password: currentPassword,
          new_password: newPassword,
          confirm_password: confirmNewPassword,
        }),
      });
      setCurrentPassword("");
      setNewPassword("");
      setConfirmNewPassword("");
      setNotice("Password updated securely.");
    } catch (err: any) {
      setError(err.message || "Password change failed.");
    }
  };

  const togglePref = async (key: string) => {
    if (!prefs) return;
    const next = { ...prefs, [key]: !prefs[key] };
    setPrefs(next);
    try {
      await api.request("/api/v1/notifications/preferences", {
        method: "PUT",
        body: JSON.stringify({ [key]: next[key] }),
      });
      setNotice("Notification preference updated.");
    } catch (err: any) {
      setError(err.message || "Unable to update notification preference.");
    }
  };

  const handleDeleteAccount = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await api.request("/api/v1/auth/account", {
        method: "DELETE",
        body: JSON.stringify({ password: deletePassword }),
      });
      await logout();
    } catch (err: any) {
      setError(err.message || "Account deletion failed.");
    }
  };

  const handleToggleConsentPermission = async (
    key: keyof OptionalPermissionsState,
    allowed: boolean
  ) => {
    setError(null);
    setNotice(null);
    const next = { ...permissions, [key]: allowed };
    setPermissions(next);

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

    try {
      const updated = await api.request<any>("/api/v1/consents/permissions", {
        method: "PUT",
        body: JSON.stringify({
          [key]: allowed,
          selected_language: lang,
        }),
      });
      setConsentInfo(updated);
      loadConsentData();
      await refreshUser();
      setNotice(t("priv_saved_notice"));
    } catch (err: any) {
      setError(err.message || "Failed to update permission.");
    }
  };

  const handleWithdrawAllOptionalConsent = async () => {
    setError(null);
    setNotice(null);
    try {
      const updated = await api.request<any>("/api/v1/consents/withdraw-all", {
        method: "POST",
      });
      setConsentInfo(updated);
      setPermissions({
        bank_mfs_connection_allowed: false,
        device_security_monitoring_allowed: false,
        notification_access_allowed: false,
        location_access_allowed: false,
        transaction_analysis_allowed: false,
      });
      loadConsentData();
      await refreshUser();
      setNotice(t("priv_withdrawn_notice"));
    } catch (err: any) {
      setError(err.message || "Failed to withdraw optional permissions.");
    }
  };

  const handleExportPersonalData = async () => {
    setError(null);
    setNotice(null);
    try {
      const bundle = await api.request<any>("/api/v1/consents/export-data");
      const blob = new Blob([JSON.stringify(bundle, null, 2)], {
        type: "application/json",
      });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `fraudshield-personal-data-${user?.user_code || "export"}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      loadConsentData();
      setNotice(t("priv_exported_notice"));
    } catch (err: any) {
      setError(err.message || "Failed to export personal data.");
    }
  };

  const prefLanguageLabel =
    SUPPORTED_LANGUAGES.find((l) => l.code === (user?.preferred_language || "en"))?.nativeLabel ||
    (user?.preferred_language || "en").toUpperCase();

  return (
    <div className="space-y-5 max-w-5xl">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <UserCheck className="w-6 h-6 text-[#a78bfa]" />
          <span>{t("profile_title")}</span>
        </h1>
      </div>

      {notice && (
        <div className="p-3 rounded-lg bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300">
          {notice}
        </div>
      )}
      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* Profile Header Card */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-2xl p-5 sm:p-6 flex flex-col sm:flex-row sm:items-center justify-between gap-5">
        <div className="flex flex-col sm:flex-row sm:items-center gap-4 min-w-0">
          <div className="relative w-24 h-24 shrink-0 self-start sm:self-auto">
            <UserAvatar
              fullName={user?.full_name}
              email={user?.email}
              avatarUrl={user?.avatar_url}
              size="xl"
              className="border-2 border-purple-500/60"
            />
            <button
              type="button"
              onClick={() => setPhotoModalOpen(true)}
              aria-label="Change Profile Photo"
              data-testid="avatar-camera-overlay-btn"
              className="absolute bottom-0 right-0 w-8 h-8 rounded-full bg-[#4c3599] hover:bg-[#5e42bd] border-2 border-[#0d1322] text-white flex items-center justify-center shadow-lg transition-transform hover:scale-105"
            >
              <Camera className="w-4 h-4" />
            </button>
          </div>

          <div className="min-w-0 space-y-1.5">
            <div className="flex flex-wrap items-center gap-2">
              <h2 className="text-lg sm:text-xl font-bold text-white truncate">
                {user?.full_name}
              </h2>
              <span
                className={`px-2 py-0.5 rounded-full text-[10.5px] font-semibold uppercase tracking-wide border ${
                  user?.status === "active"
                    ? "bg-emerald-500/15 border-emerald-500/35 text-emerald-300"
                    : "bg-amber-500/15 border-amber-500/35 text-amber-300"
                }`}
              >
                {user?.status || "active"}
              </span>
              {user?.mfa_enabled && (
                <span className="px-2 py-0.5 rounded-full text-[10.5px] font-semibold bg-purple-500/15 border border-purple-500/35 text-purple-200">
                  MFA Enabled
                </span>
              )}
            </div>
            <div className="text-xs text-slate-300 truncate">{user?.email}</div>
            {user?.created_at && (
              <div className="text-[11px] text-slate-400 flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-purple-300 shrink-0" />
                <span>Member since {formatDate(user.created_at)}</span>
              </div>
            )}
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={() => {
              editSectionRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
              window.setTimeout(() => fullNameInputRef.current?.focus(), 200);
            }}
            className="px-3.5 py-2 rounded-xl bg-[#141c33] hover:bg-[#1c2645] border border-[#26355c] text-xs font-semibold text-slate-100 inline-flex items-center gap-1.5"
          >
            <Edit3 className="w-3.5 h-3.5 text-sky-400" />
            <span>Edit Profile</span>
          </button>

          <button
            type="button"
            onClick={() => setPhotoModalOpen(true)}
            data-testid="profile-change-photo-btn"
            className="px-3.5 py-2 rounded-xl bg-gradient-to-r from-[#5b3ec4] to-[#e11d48] hover:brightness-110 text-xs font-semibold text-white inline-flex items-center gap-1.5 shadow-[0_0_16px_rgba(167,139,250,0.22)]"
          >
            <Camera className="w-3.5 h-3.5" />
            <span>Change Photo</span>
          </button>

          {user?.avatar_url && (
            <button
              type="button"
              onClick={handleQuickRemovePhoto}
              className="px-3 py-2 rounded-xl bg-red-500/12 hover:bg-red-500/22 border border-red-500/35 text-xs font-semibold text-red-300 inline-flex items-center gap-1.5"
            >
              <Trash2 className="w-3.5 h-3.5" />
              <span>Remove Photo</span>
            </button>
          )}
        </div>
      </div>

      {/* Verified Account Information Panel (Strictly Real Data Only) */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 sm:p-6 text-xs space-y-4">
        <div className="font-bold text-white uppercase tracking-wider flex items-center gap-2">
          <UserCheck className="w-4 h-4 text-purple-400" />
          <span>Profile Information</span>
        </div>
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          <div className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d]">
            <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5">
              <UserCheck className="w-3.5 h-3.5 text-purple-300" />
              <span>Full Name</span>
            </div>
            <div className="text-white font-semibold mt-1 truncate">{user?.full_name}</div>
          </div>

          <div className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d]">
            <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5">
              <Mail className="w-3.5 h-3.5 text-sky-400" />
              <span>Email Address</span>
            </div>
            <div className="text-white font-semibold mt-1 truncate">{user?.email}</div>
          </div>

          {user?.phone_number && (
            <div className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d]">
              <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5">
                <Phone className="w-3.5 h-3.5 text-emerald-400" />
                <span>Phone Number</span>
              </div>
              <div className="text-white font-mono font-semibold mt-1 truncate">
                {user.phone_number}
              </div>
            </div>
          )}

          {user?.country && (
            <div className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d]">
              <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5">
                <MapPin className="w-3.5 h-3.5 text-rose-400" />
                <span>Country</span>
              </div>
              <div className="text-white font-semibold mt-1 truncate">{user.country}</div>
            </div>
          )}

          <div className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d]">
            <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5">
              <Globe className="w-3.5 h-3.5 text-purple-300" />
              <span>Preferred Language</span>
            </div>
            <div className="text-white font-semibold mt-1 truncate">{prefLanguageLabel}</div>
          </div>

          {user?.created_at && (
            <div className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d]">
              <div className="text-[10.5px] text-slate-400 flex items-center gap-1.5">
                <Calendar className="w-3.5 h-3.5 text-sky-400" />
                <span>Account Creation Date</span>
              </div>
              <div className="text-white font-semibold mt-1 truncate">
                {formatDate(user.created_at)}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {/* Profile + Language */}
        <form
          ref={editSectionRef}
          onSubmit={handleSaveProfile}
          className="lg:col-span-6 bg-[#0d1322] border border-[#1d2842] rounded-xl p-6 space-y-4 text-xs"
        >
          <div className="font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <Globe className="w-4 h-4 text-purple-400" />
            <span>Account Profile &amp; {t("preferred_language")}</span>
          </div>

          <div>
            <label className="block text-slate-400 mb-1">{t("full_name")}</label>
            <input
              ref={fullNameInputRef}
              type="text"
              required
              value={fullName}
              onChange={(e) => setFullName(e.target.value)}
              className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
            />
          </div>

          <div>
            <label className="block text-slate-400 mb-1">{t("email_address")}</label>
            <input
              type="email"
              disabled
              value={user?.email || ""}
              className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a]/60 border border-[#1a2238] text-slate-400"
            />
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div>
              <label className="block text-slate-400 mb-1">{t("phone_number")}</label>
              <input
                type="text"
                value={phone}
                onChange={(e) => setPhone(e.target.value)}
                placeholder="+88017XXXXXXXX"
                className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white font-mono"
              />
            </div>
            <div>
              <label className="block text-slate-400 mb-1">{t("country")}</label>
              <input
                type="text"
                value={country}
                onChange={(e) => setCountry(e.target.value)}
                className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
              />
            </div>
          </div>

          <div>
            <label className="block text-slate-400 mb-1">{t("preferred_language")}</label>
            <select
              value={prefLang}
              onChange={(e) => setPrefLang(e.target.value as LangCode)}
              className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
            >
              {SUPPORTED_LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>
                  {l.nativeLabel} ({l.englishName})
                </option>
              ))}
            </select>
          </div>

          <button
            type="submit"
            className="w-full sm:w-auto px-5 py-2.5 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold"
          >
            {t("save_profile")}
          </button>
        </form>

        {/* Change Password */}
        <form
          onSubmit={handleChangePassword}
          className="lg:col-span-6 bg-[#0d1322] border border-[#1d2842] rounded-xl p-6 space-y-4 text-xs"
        >
          <div className="font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <KeyRound className="w-4 h-4 text-purple-400" />
            <span>{t("change_password")}</span>
          </div>

          <div>
            <label className="block text-slate-400 mb-1">Current Password</label>
            <input
              type="password"
              required
              value={currentPassword}
              onChange={(e) => setCurrentPassword(e.target.value)}
              className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
            />
          </div>

          <div>
            <label className="block text-slate-400 mb-1">New Strong Password</label>
            <input
              type="password"
              required
              minLength={8}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              placeholder="Upper, lower, digit, special char"
              className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
            />
          </div>

          <div>
            <label className="block text-slate-400 mb-1">{t("confirm_password")}</label>
            <input
              type="password"
              required
              minLength={8}
              value={confirmNewPassword}
              onChange={(e) => setConfirmNewPassword(e.target.value)}
              className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
            />
          </div>

          <button
            type="submit"
            className="w-full sm:w-auto px-5 py-2.5 rounded-lg bg-blue-600 hover:bg-blue-500 text-white font-semibold"
          >
            {t("change_password")}
          </button>
        </form>
      </div>

      {/* Notification Preferences & Account Deletion */}
      <div ref={settingsSectionRef} className="grid grid-cols-1 lg:grid-cols-12 gap-5">
        {prefs && (
          <div className="lg:col-span-7 bg-[#0d1322] border border-[#1d2842] rounded-xl p-6 space-y-3 text-xs">
            <div className="font-bold text-white uppercase tracking-wider flex items-center gap-2">
              <Bell className="w-4 h-4 text-purple-400" />
              <span>Real-Time Notification Preferences</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5">
              {[
                ["fraud_alerts", "Fraud Alerts (30–79%)"],
                ["critical_risk", "Critical Risk (80–100%)"],
                ["new_device_login", "New Device Sign-In"],
                ["account_connections", "Bank / MFS Connect & Disconnect"],
                ["suspicious_login", "Suspicious Login Warnings"],
                ["tx_review", "Transaction Review Updates"],
                ["email_notifications", "Security Email Notifications"],
              ].map(([key, label]) => (
                <label
                  key={key}
                  className="flex items-center justify-between p-2.5 rounded-lg bg-[#080d1a] border border-[#1a243d] cursor-pointer"
                >
                  <span className="text-slate-200">{label}</span>
                  <input
                    type="checkbox"
                    checked={Boolean(prefs[key])}
                    onChange={() => togglePref(key)}
                    className="accent-purple-500 w-4 h-4"
                  />
                </label>
              ))}
            </div>
          </div>
        )}

        <form
          onSubmit={handleDeleteAccount}
          className="lg:col-span-5 bg-[#0d1322] border border-red-500/30 rounded-xl p-6 space-y-3 text-xs"
        >
          <div className="font-bold text-red-400 uppercase tracking-wider flex items-center gap-2">
            <ShieldAlert className="w-4 h-4" />
            <span>{t("delete_account")}</span>
          </div>
          <p className="text-slate-400 leading-relaxed">
            Permanently delete your account and all data.
          </p>
          <input
            type="password"
            required
            value={deletePassword}
            onChange={(e) => setDeletePassword(e.target.value)}
            placeholder="Confirm password to delete"
            className="w-full px-3 py-2.5 rounded-lg bg-[#080d1a] border border-red-500/30 text-white"
          />
          <button
            type="submit"
            className="w-full sm:w-auto px-4 py-2.5 rounded-lg bg-red-600/80 hover:bg-red-600 text-white font-semibold inline-flex items-center justify-center gap-1.5"
          >
            <Trash2 className="w-3.5 h-3.5" />
            <span>{t("delete_account")}</span>
          </button>
        </form>
      </div>

      {/* Dashboard -> Settings -> Privacy & Permissions (User Consent Management) */}
      <div ref={privacySectionRef} className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-6 space-y-5 text-xs">
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 border-b border-[#18223a] pb-4">
          <div>
            <div className="font-bold text-white text-sm uppercase tracking-wider flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              <span>{t("priv_tab_title")}</span>
            </div>
            <p className="text-slate-400 mt-1 leading-relaxed">{t("priv_tab_sub")}</p>
          </div>

          <div className="flex flex-wrap items-center gap-2 shrink-0">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 font-semibold">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>{t("priv_status_accepted")}</span>
            </span>
            <span className="px-2.5 py-1 rounded bg-[#080d1a] border border-[#1a243d] text-slate-300 font-mono">
              v{consentInfo?.agreement_version || "1.0.0"} • {consentInfo?.policy_version || "2026.11"}
            </span>
          </div>
        </div>

        {/* Action Toolbar: Review Agreements, Export Personal Data, Withdraw Optional Permissions */}
        <div className="flex flex-wrap items-center justify-between gap-2.5">
          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => setShowFullAgreements((v) => !v)}
              className="px-3.5 py-2 rounded-lg bg-[#141d33] hover:bg-[#1c2846] border border-[#26365c] text-purple-200 font-semibold inline-flex items-center gap-1.5"
            >
              <FileText className="w-3.5 h-3.5 text-purple-400" />
              <span>
                {showFullAgreements ? t("priv_hide_agreements") : t("priv_view_agreements")}
              </span>
            </button>

            <button
              type="button"
              onClick={handleExportPersonalData}
              className="px-3.5 py-2 rounded-lg bg-blue-600/20 hover:bg-blue-600/30 border border-blue-500/40 text-blue-200 font-semibold inline-flex items-center gap-1.5"
            >
              <Download className="w-3.5 h-3.5" />
              <span>{t("priv_export_data")}</span>
            </button>
          </div>

          <button
            type="button"
            onClick={handleWithdrawAllOptionalConsent}
            className="px-3.5 py-2 rounded-lg bg-amber-500/15 hover:bg-amber-500/25 border border-amber-500/40 text-amber-200 font-semibold inline-flex items-center gap-1.5"
          >
            <RotateCcw className="w-3.5 h-3.5" />
            <span>{t("priv_withdraw_all")}</span>
          </button>
        </div>

        {/* Expandable Full Terms & Privacy Policy Viewer */}
        {showFullAgreements && (
          <div className="rounded-xl bg-[#080d1a] border border-[#1a243d] p-4 space-y-3 max-h-96 overflow-y-auto">
            {AGREEMENT_SECTIONS_KEYS.map((sec) => {
              const Icon = sec.icon;
              return (
                <div
                  key={sec.id}
                  className="p-3 rounded-lg bg-[#0b1222] border border-[#18223a] space-y-1"
                >
                  <div className="font-bold text-white flex items-center gap-2">
                    <Icon className="w-3.5 h-3.5 text-purple-400" />
                    <span>{t(sec.titleKey)}</span>
                  </div>
                  <p className="text-slate-300 leading-relaxed">{t(sec.bodyKey)}</p>
                </div>
              );
            })}
          </div>
        )}

        {/* Granular Optional Permission Controls */}
        <div className="space-y-2.5 fs-focus-group">
          {OPTIONAL_PERMISSION_CARDS.map((card) => {
            const Icon = card.icon;
            const isAllowed = permissions[card.key];
            return (
              <div
                key={card.key}
                className={`fs-focus-item p-4 rounded-xl border flex flex-col sm:flex-row sm:items-center justify-between gap-3 ${
                  isAllowed
                    ? "bg-emerald-950/15 border-emerald-500/40"
                    : "bg-[#080d1a] border-[#1a243d]"
                }`}
              >
                <div className="space-y-1 flex-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <Icon
                      className={`w-4 h-4 ${isAllowed ? "text-emerald-400" : "text-purple-400"}`}
                    />
                    <span className="font-bold text-white">{t(card.titleKey)}</span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold ${
                        isAllowed
                          ? "bg-emerald-500/20 text-emerald-300 border border-emerald-500/40"
                          : "bg-slate-800 text-slate-400 border border-slate-700"
                      }`}
                    >
                      {isAllowed ? t("agr_perm_allowed_status") : t("agr_perm_declined_status")}
                    </span>
                  </div>
                  <p className="text-slate-400 leading-relaxed">{t(card.descKey)}</p>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleToggleConsentPermission(card.key, true)}
                    className={`px-3 py-1.5 rounded-lg font-bold inline-flex items-center gap-1 transition-all ${
                      isAllowed
                        ? "bg-emerald-600 text-white"
                        : "bg-[#11192e] text-slate-300 hover:text-white border border-[#223052]"
                    }`}
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>{t("agr_perm_allow")}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => handleToggleConsentPermission(card.key, false)}
                    className={`px-3 py-1.5 rounded-lg font-bold inline-flex items-center gap-1 transition-all ${
                      !isAllowed
                        ? "bg-slate-700 text-white border border-slate-500/50"
                        : "bg-[#11192e] text-slate-400 hover:text-white border border-[#223052]"
                    }`}
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    <span>{t("agr_perm_decline")}</span>
                  </button>
                </div>
              </div>
            );
          })}
        </div>

        {/* Consent Audit History */}
        <div className="pt-3 border-t border-[#18223a] space-y-2.5">
          <div className="font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <History className="w-4 h-4 text-purple-400" />
            <span>{t("priv_history_title")}</span>
          </div>

          {consentHistory.length === 0 ? (
            <div className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d] text-slate-400">
              {t("priv_history_empty")}
            </div>
          ) : (
            <div className="max-h-56 overflow-y-auto space-y-2">
              {consentHistory.map((item) => (
                <div
                  key={item.id}
                  className="p-3 rounded-lg bg-[#080d1a] border border-[#1a243d] flex flex-col sm:flex-row sm:items-center justify-between gap-2"
                >
                  <div className="space-y-0.5">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="px-2 py-0.5 rounded bg-purple-500/15 border border-purple-500/30 text-purple-300 font-mono font-bold text-[11px]">
                        {item.event_type}
                      </span>
                      <span className="text-slate-300 font-mono text-[11px]">
                        v{item.agreement_version} • Policy {item.policy_version} • Lang:{" "}
                        {String(item.selected_language || "en").toUpperCase()}
                      </span>
                    </div>
                    {item.notes && <div className="text-slate-400">{item.notes}</div>}
                  </div>
                  <div className="text-[11px] font-mono text-slate-500 shrink-0">
                    {item.created_at ? formatLocalDateTime(item.created_at) : ""}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      <ProfilePhotoModal
        open={photoModalOpen}
        onClose={() => setPhotoModalOpen(false)}
        onSuccess={(msg) => {
          setError(null);
          setNotice(msg);
        }}
      />
    </div>
  );
};
