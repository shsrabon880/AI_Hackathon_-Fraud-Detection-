import React, { useCallback, useEffect, useState } from "react";
import {
  ArrowUpDown,
  Building2,
  ExternalLink,
  Eye,
  Info,
  Landmark,
  RefreshCw,
  Search,
  Settings2,
  ShieldAlert,
  ShieldCheck,
  Unlink,
  Upload,
  X,
} from "lucide-react";
import {
  ConnectedAccountManageModal,
  InstitutionDetailsModal,
  OAuthConsentModal,
  StatementUploadModal,
} from "../components/BankDirectoryModals";
import { CountrySelector } from "../components/CountrySelector";
import { InstitutionLogo } from "../components/InstitutionLogo";
import { useAuth } from "../context/AuthContext";
import { useLanguage } from "../context/LanguageContext";
import { api } from "../services/api";
import { formatLocalDateTime } from "../utils/dateTime";
import {
  ConnectedAccount,
  DirectoryCountry,
  DirectoryInstitution,
} from "../types/connectors";

const DIRECTORY_UI_LABELS: Record<
  string,
  {
    title: string;
    subtitle: string;
    zeroCred: string;
    tabDirectory: string;
    tabConnected: string;
    allCategories: string;
    noConnected: string;
  }
> = {
  en: {
    title: "Banking Directory",
    subtitle: "Choose your country to browse verified banks & wallets and link accounts safely.",
    zeroCred: "No passwords, PINs, or OTPs required",
    tabDirectory: "Banks & Wallets",
    tabConnected: "Connected",
    allCategories: "All",
    noConnected: "No accounts connected yet. Pick any supported bank or wallet to link safely.",
  },
  bn: {
    title: "ব্যাংক ও MFS ডিরেক্টরি",
    subtitle: "দেশ বেছে নিয়ে যাচাইকৃত ব্যাংক বা মোবাইল ওয়ালেট সহজেই যুক্ত করুন।",
    zeroCred: "পিন, পাসওয়ার্ড বা OTP ছাড়াই নিরাপদ",
    tabDirectory: "ব্যাংক ও ওয়ালেট",
    tabConnected: "সংযুক্ত অ্যাকাউন্ট",
    allCategories: "সবগুলো",
    noConnected: "এখনও কোনো অ্যাকাউন্ট যুক্ত করা হয়নি। ডিরেক্টরি থেকে ব্যাংক বা MFS বেছে নিন।",
  },
  ar: {
    title: "الدليل المصرفي",
    subtitle: "اختر دولتك لتصفح البنوك والمحافظ المعتمدة وربط حسابك بأمان.",
    zeroCred: "بدون كلمات مرور أو PIN أو OTP",
    tabDirectory: "البنوك والمحافظ",
    tabConnected: "الحسابات المرتبطة",
    allCategories: "الكل",
    noConnected: "لا توجد حسابات مرتبطة بعد. اختر مؤسسة مدعومة للبدء.",
  },
  zh: {
    title: "银行与钱包目录",
    subtitle: "按国家查看受监管银行与钱包，并安全连接账户。",
    zeroCred: "无需密码、PIN 或验证码",
    tabDirectory: "银行与钱包",
    tabConnected: "已连接",
    allCategories: "全部",
    noConnected: "暂无已连接账户，请从目录中选择支持机构。",
  },
  fr: {
    title: "Annuaire Bancaire",
    subtitle: "Choisissez un pays pour explorer les banques vérifiées et lier un compte.",
    zeroCred: "Aucun mot de passe, PIN ou OTP requis",
    tabDirectory: "Banques & Portefeuilles",
    tabConnected: "Connectés",
    allCategories: "Tous",
    noConnected: "Aucun compte connecté pour le moment.",
  },
  es: {
    title: "Directorio Bancario",
    subtitle: "Elige tu país para ver bancos verificados y vincular cuentas.",
    zeroCred: "Sin contraseñas, PIN ni códigos OTP",
    tabDirectory: "Bancos y Billeteras",
    tabConnected: "Conectados",
    allCategories: "Todos",
    noConnected: "Aún no tienes cuentas conectadas.",
  },
  ru: {
    title: "Справочник банков",
    subtitle: "Выберите страну, чтобы найти проверенные банки и подключить счёт.",
    zeroCred: "Без паролей, PIN и кодов OTP",
    tabDirectory: "Банки и кошельки",
    tabConnected: "Подключённые",
    allCategories: "Все",
    noConnected: "Подключённых счетов пока нет.",
  },
  de: {
    title: "Bankenverzeichnis",
    subtitle: "Land wählen, verifizierte Banken ansehen und Konten sicher verknüpfen.",
    zeroCred: "Keine Passwörter, PINs oder OTPs",
    tabDirectory: "Banken & Wallets",
    tabConnected: "Verbunden",
    allCategories: "Alle",
    noConnected: "Noch keine verbundenen Konten.",
  },
};

const CATEGORY_SHORT_LABELS: Record<string, string> = {
  "Commercial Banks": "Commercial",
  "Government Banks": "Government",
  "Private Banks": "Private",
  "Islamic Banks": "Islamic",
  "Digital Banks": "Digital",
  "E-Banks": "E-Banks",
  "Mobile Financial Services": "MFS",
  "Other Supported Financial Institutions": "Other",
};

export const ConnectorsPage: React.FC = () => {
  const { user } = useAuth();
  const { lang, dir } = useLanguage();
  const copy = DIRECTORY_UI_LABELS[lang] || DIRECTORY_UI_LABELS.en;

  const [countries, setCountries] = useState<DirectoryCountry[]>([]);
  const [categories, setCategories] = useState<string[]>([]);
  // Never overwrite user's chosen country automatically when language changes
  const [selectedCountryCode, setSelectedCountryCode] = useState<string>(() => {
    try {
      const saved = localStorage.getItem("fs_dir_country");
      if (saved && saved.length === 2) return saved;
    } catch {
      // ignore storage errors
    }
    if (user?.country && user.country.toLowerCase().includes("united states")) return "US";
    return "BD";
  });

  const [activeCountryMeta, setActiveCountryMeta] = useState<{
    country_code: string;
    official_name: string;
    flag_emoji: string;
    regulator_name: string;
    regulator_url: string;
    open_banking_framework: string;
    total_verified: number;
    supported_count: number;
    category_counts: Record<string, number>;
  } | null>(null);

  const [institutions, setInstitutions] = useState<DirectoryInstitution[]>([]);
  const [connectedAccounts, setConnectedAccounts] = useState<ConnectedAccount[]>([]);
  const [tab, setTab] = useState<"directory" | "connected">("directory");

  // Search, Filters, Sort
  const [search, setSearch] = useState("");
  const [categoryFilter, setCategoryFilter] = useState<string>("all");
  const [availabilityFilter, setAvailabilityFilter] = useState<"all" | "supported" | "statement_only">("all");
  const [sortMode, setSortMode] = useState<"availability" | "alpha">("availability");

  // Modals & Action Feedback
  const [detailsModalInst, setDetailsModalInst] = useState<DirectoryInstitution | null>(null);
  const [authorizeModalInst, setAuthorizeModalInst] = useState<DirectoryInstitution | null>(null);
  const [uploadModalInstName, setUploadModalInstName] = useState<string | null>(null);
  const [manageAccountModal, setManageAccountModal] = useState<{
    account: ConnectedAccount;
    tab: "view" | "permissions";
  } | null>(null);
  const [feedback, setFeedback] = useState<string | null>(null);
  const [loadingDirectory, setLoadingDirectory] = useState(false);

  const handleSelectCountry = (code: string) => {
    setSelectedCountryCode(code);
    try {
      localStorage.setItem("fs_dir_country", code);
    } catch {
      // ignore
    }
  };

  // Fetch countries list when website language changes (prioritizing countries for `lang`, preserving selectedCountryCode!)
  useEffect(() => {
    let active = true;
    const fetchCountries = async () => {
      try {
        const res = await api.request<{
          countries: DirectoryCountry[];
          categories: string[];
        }>(`/api/v1/connectors/directory/countries?lang=${encodeURIComponent(lang)}`);
        if (!active) return;
        setCountries(res.countries || []);
        setCategories(res.categories || []);
      } catch {
        // ignore silent load error
      }
    };
    fetchCountries();
    return () => {
      active = false;
    };
  }, [lang]);

  const loadDirectoryAndAccounts = useCallback(async () => {
    setLoadingDirectory(true);
    try {
      const params = new URLSearchParams({
        country_code: selectedCountryCode,
        category: categoryFilter,
        availability: availabilityFilter,
        sort: sortMode,
      });
      if (search.trim()) params.set("search", search.trim());

      const [dirRes, accRes] = await Promise.all([
        api.request<{
          country: {
            country_code: string;
            official_name: string;
            flag_emoji: string;
            regulator_name: string;
            regulator_url: string;
            open_banking_framework: string;
          };
          total_verified: number;
          supported_count: number;
          category_counts: Record<string, number>;
          items: DirectoryInstitution[];
        }>(`/api/v1/connectors/directory/institutions?${params.toString()}`),
        api.request<{ items: ConnectedAccount[] }>("/api/v1/connectors/accounts"),
      ]);

      setActiveCountryMeta({
        ...dirRes.country,
        total_verified: dirRes.total_verified,
        supported_count: dirRes.supported_count,
        category_counts: dirRes.category_counts,
      });
      setInstitutions(dirRes.items || []);
      setConnectedAccounts(accRes.items || []);
    } catch (err: any) {
      setFeedback(`Directory load error: ${err.message}`);
    } finally {
      setLoadingDirectory(false);
    }
  }, [selectedCountryCode, categoryFilter, availabilityFilter, sortMode, search]);

  useEffect(() => {
    loadDirectoryAndAccounts();
  }, [loadDirectoryAndAccounts]);

  const handleRefreshAccount = async (accountId: number) => {
    try {
      await api.request(`/api/v1/connectors/accounts/${accountId}/refresh`, { method: "POST" });
      setFeedback("Account data synchronization completed cleanly.");
      await loadDirectoryAndAccounts();
    } catch (err: any) {
      setFeedback(`Refresh blocked: ${err.message}`);
    }
  };

  const handleDisconnectAccount = async (accountId: number, name: string) => {
    try {
      await api.request(`/api/v1/connectors/accounts/${accountId}/disconnect`, { method: "POST" });
      setFeedback(`Disconnected ${name} and revoked authorization token.`);
      await loadDirectoryAndAccounts();
    } catch (err: any) {
      setFeedback(`Disconnect failed: ${err.message}`);
    }
  };

  const selectedCountryDisplay =
    countries.find((c) => c.country_code === selectedCountryCode)?.display_name ||
    activeCountryMeta?.official_name ||
    selectedCountryCode;

  return (
    <div dir={dir} className="space-y-5">
      {/* Header + Compact Security Pill */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold text-white flex items-center gap-2.5">
            <Landmark className="w-6 h-6 text-[#a78bfa]" />
            <span>{copy.title}</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">{copy.subtitle}</p>
        </div>

        <div
          className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full bg-amber-500/10 border border-amber-500/25 text-[11.5px] text-amber-200"
          title="Zero-Credential Policy: Never enter bank passwords, MFS PINs, OTPs, or CVVs."
        >
          <ShieldAlert className="w-3.5 h-3.5 text-amber-400 shrink-0" />
          <span>{copy.zeroCred}</span>
        </div>
      </div>

      {/* Country Selector & Quick Stats Bar */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-2xl p-3.5 sm:p-4 flex flex-col lg:flex-row lg:items-center justify-between gap-3">
        <CountrySelector
          countries={countries}
          selectedCode={selectedCountryCode}
          onSelect={handleSelectCountry}
          lang={lang}
        />

        <div className="grid grid-cols-3 gap-2.5 flex-1">
          <div className="px-3.5 py-2.5 rounded-xl bg-[#080c17] border border-[#1a243d]">
            <div className="text-[10.5px] text-slate-400">Banks & MFS</div>
            <div className="text-base font-extrabold text-white mt-0.5">
              {activeCountryMeta?.total_verified ?? institutions.length}
            </div>
          </div>
          <div className="px-3.5 py-2.5 rounded-xl bg-[#080c17] border border-[#1a243d]">
            <div className="text-[10.5px] text-slate-400">Connectable</div>
            <div className="text-base font-extrabold text-purple-300 mt-0.5">
              {activeCountryMeta?.supported_count ?? 0}
            </div>
          </div>
          <div className="px-3.5 py-2.5 rounded-xl bg-[#080c17] border border-[#1a243d] min-w-0">
            <div className="text-[10.5px] text-slate-400">Regulator</div>
            {activeCountryMeta ? (
              <a
                href={activeCountryMeta.regulator_url}
                target="_blank"
                rel="noopener noreferrer"
                title={activeCountryMeta.open_banking_framework}
                className="text-xs font-semibold text-sky-400 hover:underline mt-1 inline-flex items-center gap-1 truncate max-w-full"
              >
                <span className="truncate">{activeCountryMeta.regulator_name}</span>
                <ExternalLink className="w-3 h-3 shrink-0" />
              </a>
            ) : (
              <span className="text-xs text-slate-500">—</span>
            )}
          </div>
        </div>
      </div>

      {/* Navigation Tabs */}
      <div className="flex flex-wrap items-center gap-6 border-b border-[#1d2842] text-sm">
        <button
          type="button"
          onClick={() => setTab("directory")}
          className={`pb-3 font-semibold border-b-2 transition-colors flex items-center gap-2 ${
            tab === "directory"
              ? "border-[#a78bfa] text-white"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          <Building2 className="w-4 h-4" />
          <span>
            {copy.tabDirectory} ({institutions.length})
          </span>
        </button>
        <button
          type="button"
          onClick={() => setTab("connected")}
          data-testid="tab-connected-accounts"
          className={`pb-3 font-semibold border-b-2 transition-colors flex items-center gap-2 ${
            tab === "connected"
              ? "border-[#a78bfa] text-white"
              : "border-transparent text-slate-400 hover:text-slate-200"
          }`}
        >
          <ShieldCheck className="w-4 h-4 text-emerald-400" />
          <span>
            {copy.tabConnected} ({connectedAccounts.length})
          </span>
        </button>
      </div>

      {feedback && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-200 flex items-center justify-between gap-2">
          <span>{feedback}</span>
          <button type="button" onClick={() => setFeedback(null)} aria-label="Dismiss notification">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {tab === "directory" ? (
        <>
          {/* Search, Availability Filter, Sort & Active Categories */}
          <div className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2.5">
              <div className="relative w-full sm:w-80">
                <Search className="w-4 h-4 text-slate-500 absolute start-3 top-2.5" />
                <input
                  type="text"
                  value={search}
                  onChange={(e) => setSearch(e.target.value)}
                  placeholder="Search bank or wallet..."
                  className="w-full ps-9 pe-3 py-2 rounded-xl bg-[#0d1322] border border-[#1d2842] text-xs text-white focus:outline-none focus:border-purple-500"
                />
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <select
                  value={availabilityFilter}
                  onChange={(e) => setAvailabilityFilter(e.target.value as any)}
                  aria-label="Filter by connection availability"
                  className="px-3 py-2 rounded-xl bg-[#0d1322] border border-[#1d2842] text-xs text-slate-200"
                >
                  <option value="all">All Statuses</option>
                  <option value="supported">Connectable Only</option>
                  <option value="statement_only">Statement Only</option>
                </select>

                <button
                  type="button"
                  onClick={() => setSortMode((s) => (s === "availability" ? "alpha" : "availability"))}
                  title="Toggle sort order"
                  className="px-3 py-2 rounded-xl bg-[#0d1322] hover:bg-[#131b30] border border-[#1d2842] text-xs text-slate-200 inline-flex items-center gap-1.5"
                >
                  <ArrowUpDown className="w-3.5 h-3.5 text-purple-400" />
                  <span>{sortMode === "availability" ? "Connectable First" : "A–Z"}</span>
                </button>
              </div>
            </div>

            {/* Category Filter Pills (Only non-empty categories for selected country) */}
            <div className="flex flex-wrap items-center gap-1.5 fs-focus-group">
              <button
                type="button"
                onClick={() => setCategoryFilter("all")}
                className={`fs-focus-nav px-3 py-1.5 rounded-lg text-[11.5px] font-medium border transition-colors ${
                  categoryFilter === "all"
                    ? "bg-[#2e2259] border-[#5b43b8] text-white"
                    : "bg-[#0d1322] border-[#1d2842] text-slate-400 hover:text-white"
                }`}
              >
                {copy.allCategories} ({activeCountryMeta?.total_verified ?? institutions.length})
              </button>
              {categories.map((cat) => {
                const count = activeCountryMeta?.category_counts?.[cat] ?? 0;
                if (count === 0 && categoryFilter !== cat) return null;
                return (
                  <button
                    key={cat}
                    type="button"
                    onClick={() => setCategoryFilter(cat)}
                    title={cat}
                    className={`fs-focus-nav px-2.5 py-1.5 rounded-lg text-[11.5px] font-medium border transition-colors ${
                      categoryFilter === cat
                        ? "bg-[#2e2259] border-[#5b43b8] text-white"
                        : "bg-[#0d1322] border-[#1d2842] text-slate-400 hover:text-white"
                    }`}
                  >
                    {CATEGORY_SHORT_LABELS[cat] || cat} ({count})
                  </button>
                );
              })}
            </div>
          </div>

          {/* Institution Directory Cards Grid */}
          {loadingDirectory && institutions.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400 bg-[#0d1322] border border-[#1d2842] rounded-xl">
              Loading banking directory...
            </div>
          ) : institutions.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400 bg-[#0d1322] border border-[#1d2842] rounded-xl">
              No banks matched your search in {selectedCountryDisplay}.
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-4 fs-focus-group">
              {institutions.map((item) => {
                const isConnected = item.connection_status === "Connected";
                return (
                  <div
                    key={item.institution_id}
                    className={`fs-focus-item bg-[#0d1322] rounded-xl p-4 sm:p-5 border transition-colors flex flex-col justify-between gap-3.5 ${
                      isConnected
                        ? "border-emerald-500/45 shadow-[0_0_24px_rgba(16,185,129,0.08)]"
                        : "border-[#1d2842] hover:border-[#364975]"
                    }`}
                  >
                    {/* Top: Real Logo + Official Name + Badge */}
                    <div className="flex items-start justify-between gap-3">
                      <div className="flex items-center gap-3 min-w-0">
                        <InstitutionLogo
                          code={item.legacy_code}
                          logoSource={item.logo_source}
                          logoVerified={item.logo_verified}
                          name={item.official_name}
                        />
                        <div className="min-w-0">
                          <h3 className="text-sm font-bold text-white leading-snug">
                            {item.official_name}
                          </h3>
                          <div className="text-[11px] text-slate-400 mt-0.5 flex flex-wrap items-center gap-1.5">
                            <span className="font-mono text-slate-300">{item.country_code}</span>
                            <span>·</span>
                            <span className="text-purple-300 font-medium">
                              {CATEGORY_SHORT_LABELS[item.institution_type] || item.institution_type}
                            </span>
                          </div>
                        </div>
                      </div>

                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-semibold border shrink-0 ${
                          isConnected
                            ? "bg-emerald-500/15 border-emerald-500/35 text-emerald-300"
                            : item.connectable
                            ? "bg-purple-500/15 border-purple-400/35 text-purple-200"
                            : "bg-slate-800/80 border-slate-700 text-slate-400"
                        }`}
                      >
                        {isConnected ? "Connected" : item.connectable ? "Connectable" : "Info Only"}
                      </span>
                    </div>

                    {/* Clean Link / Linked Account Info */}
                    <div className="text-[11px] text-slate-400 space-y-1.5 bg-[#080c17] px-3 py-2.5 rounded-lg border border-[#182238]">
                      <div className="flex items-center justify-between gap-2">
                        <span>Website</span>
                        <a
                          href={item.official_website}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="text-sky-400 hover:underline inline-flex items-center gap-1 truncate max-w-[70%]"
                        >
                          <span className="truncate">{item.official_website.replace(/^https?:\/\//, "")}</span>
                          <ExternalLink className="w-3 h-3 shrink-0" />
                        </a>
                      </div>
                      {item.connected_account && (
                        <div className="flex items-center justify-between gap-2">
                          <span>Account</span>
                          <span className="font-mono text-emerald-300">
                            {item.connected_account.masked_account_reference}
                          </span>
                        </div>
                      )}
                    </div>

                    {/* Card Action Strip */}
                    <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#182238]">
                      <div className="flex items-center gap-1.5">
                        <button
                          type="button"
                          onClick={() => setDetailsModalInst(item)}
                          className="px-2.5 py-1.5 rounded-lg bg-[#12192e] hover:bg-[#1a2442] border border-[#233154] text-xs font-medium text-slate-200 inline-flex items-center gap-1"
                        >
                          <Info className="w-3.5 h-3.5 text-sky-400" />
                          <span>Details</span>
                        </button>
                        <button
                          type="button"
                          onClick={() => setUploadModalInstName(item.official_name)}
                          className="px-2.5 py-1.5 rounded-lg bg-[#12192e] hover:bg-[#1a2442] border border-[#233154] text-xs font-medium text-slate-200 inline-flex items-center gap-1"
                        >
                          <Upload className="w-3.5 h-3.5 text-purple-300" />
                          <span>Statement</span>
                        </button>
                      </div>

                      {isConnected && item.connected_account ? (
                        <button
                          type="button"
                          onClick={() =>
                            setManageAccountModal({ account: item.connected_account!, tab: "view" })
                          }
                          className="px-3 py-1.5 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/35 text-xs font-semibold text-emerald-300"
                        >
                          Manage
                        </button>
                      ) : item.connectable ? (
                        <button
                          type="button"
                          onClick={() => setAuthorizeModalInst(item)}
                          data-testid={`connect-${item.institution_id}`}
                          className="px-3.5 py-1.5 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white text-xs font-semibold inline-flex items-center gap-1.5"
                        >
                          <ShieldCheck className="w-3.5 h-3.5" />
                          <span>Connect</span>
                        </button>
                      ) : (
                        <span
                          className="px-2.5 py-1 rounded-md bg-[#111729] border border-[#1f2942] text-[11px] font-medium text-slate-400"
                          title="Direct API not supported — upload statements or visit official website"
                        >
                          Statement Only
                        </span>
                      )}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </>
      ) : (
        /* ================= MY CONNECTED ACCOUNTS TAB ================= */
        <div className="space-y-4">
          {connectedAccounts.length === 0 ? (
            <div className="p-8 text-center text-xs text-slate-400 bg-[#0d1322] border border-[#1d2842] rounded-xl space-y-3">
              <p>{copy.noConnected}</p>
              <button
                type="button"
                onClick={() => setTab("directory")}
                className="px-4 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold"
              >
                Browse Banks
              </button>
            </div>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 fs-focus-group">
              {connectedAccounts.map((acc) => (
                <div
                  key={acc.id}
                  className="fs-focus-item bg-[#0d1322] border border-emerald-500/35 rounded-xl p-5 space-y-4 shadow-[0_0_24px_rgba(16,185,129,0.06)]"
                >
                  <div className="flex items-start justify-between gap-3">
                    <div className="flex items-center gap-3 min-w-0">
                      <InstitutionLogo
                        logoSource={acc.logo_source}
                        logoVerified={acc.logo_verified}
                        name={acc.institution_name}
                      />
                      <div className="min-w-0">
                        <h3 className="text-sm font-bold text-white truncate">{acc.institution_name}</h3>
                        <div className="text-[11px] text-slate-400">
                          {acc.country_code} · {acc.account_type}
                        </div>
                      </div>
                    </div>

                    <div className="flex flex-col items-end gap-1 shrink-0">
                      <span className="px-2 py-0.5 rounded bg-emerald-500/15 border border-emerald-500/35 text-emerald-300 text-[10.5px] font-semibold">
                        {acc.authorization_status}
                      </span>
                      {acc.is_sandbox && (
                        <span className="px-1.5 py-0.5 rounded bg-purple-500/15 border border-purple-400/30 text-purple-300 text-[9.5px] font-mono">
                          Sandbox
                        </span>
                      )}
                    </div>
                  </div>

                  <div className="grid grid-cols-2 gap-2.5 text-xs bg-[#080c17] p-3 rounded-lg border border-[#182238]">
                    <div>
                      <span className="text-slate-400 text-[10.5px] block">Account</span>
                      <span className="font-mono text-white font-semibold">{acc.masked_account_reference}</span>
                    </div>
                    <div>
                      <span className="text-slate-400 text-[10.5px] block">Last Sync</span>
                      <span className="text-slate-200 text-[11px]">
                        {acc.last_sync_at ? formatLocalDateTime(acc.last_sync_at) : "Never"}
                      </span>
                    </div>
                    <div className="col-span-2">
                      <span className="text-slate-400 text-[10.5px] block mb-1">Permissions</span>
                      <div className="flex flex-wrap gap-1.5">
                        {acc.granted_permissions.map((perm) => (
                          <span
                            key={perm}
                            className="px-2 py-0.5 rounded bg-[#131b30] border border-[#233154] text-[10.5px] text-sky-200"
                          >
                            {perm}
                          </span>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#182238]">
                    <div className="flex flex-wrap items-center gap-1.5">
                      <button
                        type="button"
                        onClick={() => setManageAccountModal({ account: acc, tab: "view" })}
                        className="px-2.5 py-1.5 rounded-lg bg-[#141c30] hover:bg-[#1d2945] border border-[#243252] text-xs text-slate-200 inline-flex items-center gap-1"
                      >
                        <Eye className="w-3.5 h-3.5 text-sky-400" />
                        <span>View</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRefreshAccount(acc.id)}
                        className="px-2.5 py-1.5 rounded-lg bg-blue-500/15 hover:bg-blue-500/25 border border-blue-500/30 text-xs text-blue-300 inline-flex items-center gap-1"
                      >
                        <RefreshCw className="w-3.5 h-3.5" />
                        <span>Refresh</span>
                      </button>
                      <button
                        type="button"
                        onClick={() => setManageAccountModal({ account: acc, tab: "permissions" })}
                        className="px-2.5 py-1.5 rounded-lg bg-[#141c30] hover:bg-[#1d2945] border border-[#243252] text-xs text-purple-200 inline-flex items-center gap-1"
                      >
                        <Settings2 className="w-3.5 h-3.5 text-purple-400" />
                        <span>Permissions</span>
                      </button>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleDisconnectAccount(acc.id, acc.institution_name)}
                      className="px-3 py-1.5 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/35 text-xs font-semibold text-red-300 inline-flex items-center gap-1"
                    >
                      <Unlink className="w-3.5 h-3.5" />
                      <span>Disconnect</span>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Modals */}
      {detailsModalInst && (
        <InstitutionDetailsModal
          institution={detailsModalInst}
          onClose={() => setDetailsModalInst(null)}
          onConnect={(inst) => setAuthorizeModalInst(inst)}
          onUploadStatement={(inst) => setUploadModalInstName(inst.official_name)}
        />
      )}

      {authorizeModalInst && (
        <OAuthConsentModal
          institution={authorizeModalInst}
          onClose={() => setAuthorizeModalInst(null)}
          onSuccess={async (msg) => {
            setFeedback(msg);
            await loadDirectoryAndAccounts();
          }}
        />
      )}

      {manageAccountModal && (
        <ConnectedAccountManageModal
          account={manageAccountModal.account}
          initialTab={manageAccountModal.tab}
          onClose={() => setManageAccountModal(null)}
          onUpdated={async (msg) => {
            setFeedback(msg);
            await loadDirectoryAndAccounts();
          }}
        />
      )}

      {uploadModalInstName && (
        <StatementUploadModal
          institutionName={uploadModalInstName}
          onClose={() => setUploadModalInstName(null)}
          onUploaded={async (msg) => setFeedback(msg)}
        />
      )}
    </div>
  );
};
