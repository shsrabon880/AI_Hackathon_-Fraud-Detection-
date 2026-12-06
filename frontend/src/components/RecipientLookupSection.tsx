import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Building2,
  CheckCircle2,
  Clock,
  Download,
  FileSearch,
  History,
  Landmark,
  Loader2,
  Phone,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Trash2,
  User,
  X,
  XCircle,
} from "lucide-react";
import { useRiskDecision } from "../context/RiskDecisionContext";
import { api } from "../services/api";
import { generateAndDownloadIncidentPdf } from "../services/reportDownloader";
import { formatLocalDateTime } from "../utils/dateTime";
import { GoogleGeoMap } from "./GoogleGeoMap";
import { InstitutionLogo } from "./InstitutionLogo";
import { RiskGauge } from "./RiskGauge";

const BD_BANKS = [
  { code: "city_bank", name: "City Bank" },
  { code: "dbbl", name: "Dutch-Bangla Bank Limited" },
  { code: "dhaka_bank", name: "Dhaka Bank" },
  { code: "islami_bank", name: "Islami Bank Bangladesh" },
  { code: "trust_bank", name: "Trust Bank" },
  { code: "ebl", name: "Eastern Bank Limited (EBL)" },
  { code: "brac_bank", name: "BRAC Bank" },
  { code: "bank_asia", name: "Bank Asia" },
  { code: "prime_bank", name: "Prime Bank" },
  { code: "scb_bd", name: "Standard Chartered Bangladesh" },
];

const JUDGE_SCENARIOS = [
  {
    id: "A",
    label: "Scenario A: Low Risk",
    cls: "bg-emerald-500/15 border-emerald-500/35 text-emerald-300",
    phone: "01711223344",
    bankCode: "brac_bank",
    bankName: "BRAC Bank",
    account: "100234567890",
  },
  {
    id: "B",
    label: "Scenario B: Medium Risk",
    cls: "bg-orange-500/15 border-orange-500/35 text-orange-300",
    phone: "01855992211",
    bankCode: "dhaka_bank",
    bankName: "Dhaka Bank",
    account: "300998877665",
  },
  {
    id: "C",
    label: "Scenario C: High Risk",
    cls: "bg-red-500/15 border-red-500/35 text-red-300",
    phone: "01999884433",
    bankCode: "islami_bank",
    bankName: "Islami Bank Bangladesh",
    account: "400999884491",
  },
];

export const RecipientLookupSection: React.FC = () => {
  const { triggerLookupRiskAlert } = useRiskDecision();
  const [activeTab, setActiveTab] = useState<"phone" | "bank">("phone");
  const [demoMode, setDemoMode] = useState(true);

  // Phone Lookup State
  const [phoneInput, setPhoneInput] = useState("");
  const [phoneData, setPhoneData] = useState<any | null>(null);
  const [txFilter, setTxFilter] = useState("");
  const [loadingPhone, setLoadingPhone] = useState(false);

  // Bank Lookup State
  const [bankSearch, setBankSearch] = useState("");
  const [selectedBankCode, setSelectedBankCode] = useState("brac_bank");
  const [accountNumber, setAccountNumber] = useState("100234567890");
  const [holderName, setHolderName] = useState("");
  const [accountType, setAccountType] = useState("Savings Account");
  const [bankData, setBankData] = useState<any | null>(null);
  const [loadingBank, setLoadingBank] = useState(false);

  // AI Intelligence Report & Privacy Consent
  const [aiConsent, setAiConsent] = useState(false);
  const [aiReport, setAiReport] = useState<{
    summary: string;
    engine: string;
    source_type: string;
    disclaimer: string;
  } | null>(null);
  const [loadingAi, setLoadingAi] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Unified Multi-Identifier Recipient Lookup & Search History
  const [unifiedType, setUnifiedType] = useState<
    "phone" | "bank_account" | "mfs_account" | "transaction_id" | "recipient_ref"
  >("phone");
  const [unifiedQuery, setUnifiedQuery] = useState("");
  const [unifiedProvider, setUnifiedProvider] = useState("");
  const [unifiedLoading, setUnifiedLoading] = useState(false);
  const [unifiedResult, setUnifiedResult] = useState<any | null>(null);
  const [searchHistory, setSearchHistory] = useState<any[]>([]);
  const [pdfDownloading, setPdfDownloading] = useState(false);
  const [pdfNotice, setPdfNotice] = useState<string | null>(null);

  const loadSearchHistory = async () => {
    try {
      const res = await api.request<{ items: any[] }>("/api/v1/recipient-intel/history?limit=15");
      setSearchHistory(res.items || []);
    } catch {
      // ignore initial history load failures
    }
  };

  useEffect(() => {
    loadSearchHistory();
  }, []);

  const runUnifiedLookup = async (
    typeVal = unifiedType,
    queryVal = unifiedQuery,
    providerVal = unifiedProvider
  ) => {
    const cleaned = queryVal.trim();
    if (cleaned.length < 2) {
      setError("Enter a valid Phone, Account Number, Transaction ID, or Recipient Reference ID.");
      return;
    }
    setError(null);
    setPdfNotice(null);
    setUnifiedLoading(true);
    try {
      const res = await api.request<any>("/api/v1/recipient-intel/lookup", {
        method: "POST",
        body: JSON.stringify({
          identifier_type: typeVal,
          query: cleaned,
          provider_name: providerVal.trim() || null,
          demo_mode: demoMode,
        }),
      });
      setUnifiedResult(res);
      await loadSearchHistory();
    } catch (err: any) {
      setError(err.message || "Recipient lookup failed.");
    } finally {
      setUnifiedLoading(false);
    }
  };

  const handleClearUnified = () => {
    setUnifiedQuery("");
    setUnifiedProvider("");
    setUnifiedResult(null);
    setError(null);
    setPdfNotice(null);
  };

  const handleClearSearchHistory = async () => {
    try {
      await api.request("/api/v1/recipient-intel/history", { method: "DELETE" });
      setSearchHistory([]);
      setPdfNotice("Search history cleared.");
    } catch (err: any) {
      setError(err.message || "Unable to clear search history.");
    }
  };

  const handleDownloadRecipientPdf = async () => {
    const elig = unifiedResult?.pdf_report_eligibility;
    if (!elig?.eligible) {
      setError(elig?.reason || "Insufficient authorized database evidence to generate a PDF report.");
      return;
    }
    setError(null);
    setPdfNotice(null);
    setPdfDownloading(true);
    try {
      const report = await generateAndDownloadIncidentPdf({
        transactionId: elig.primary_transaction_id ?? undefined,
        txRef: elig.primary_tx_ref ?? undefined,
        alertId: elig.primary_alert_id ?? undefined,
        recipientQuery: unifiedResult.recipient_ref_id,
      });
      setPdfNotice(
        `Fraud Incident PDF (${report.report_id}) downloaded · SHA-256: ${report.pdf_sha256.slice(0, 14)}...`
      );
    } catch (err: any) {
      setError(err.message || "Unable to generate Fraud Incident PDF.");
    } finally {
      setPdfDownloading(false);
    }
  };

  const lookupPhone = async (phoneVal: string, useDemo = demoMode, triggerAlert = false) => {
    const cleaned = phoneVal.trim();
    if (cleaned.length < 6) {
      setError("Please enter a valid Bangladeshi mobile number (01XXXXXXXXX or +8801XXXXXXXXX).");
      return;
    }
    setError(null);
    setAiReport(null);
    setLoadingPhone(true);
    try {
      const res = await api.request<any>(
        `/api/v1/recipient-intel/phone?phone=${encodeURIComponent(cleaned)}&demo_mode=${useDemo}`
      );
      setPhoneData(res);
      if (triggerAlert && typeof res?.risk_analysis?.risk_score === "number") {
        await triggerLookupRiskAlert({
          risk_score: res.risk_analysis.risk_score,
          recipient_name:
            res.profile?.verified_name && res.profile.verified_name !== "Not Available"
              ? res.profile.verified_name
              : "Mobile Recipient",
          recipient_account_masked: `****${cleaned.slice(-4)}`,
          dest_institution: res.profile?.mobile_operator || "BD Mobile / MFS",
          source_institution: "FraudShield Wallet Check",
          location_label: res.profile?.address_region || "Dhaka, Bangladesh",
        });
      }
    } catch (err: any) {
      setError(err.message || "Phone lookup failed.");
    } finally {
      setLoadingPhone(false);
    }
  };

  const lookupBank = async (
    bCode = selectedBankCode,
    acct = accountNumber,
    hName = holderName,
    aType = accountType,
    triggerAlert = false
  ) => {
    const bankObj = BD_BANKS.find((b) => b.code === bCode) || BD_BANKS[0];
    setError(null);
    setAiReport(null);
    setLoadingBank(true);
    try {
      const res = await api.request<any>("/api/v1/recipient-intel/bank", {
        method: "POST",
        body: JSON.stringify({
          bank_code: bankObj.code,
          bank_name: bankObj.name,
          account_number: acct,
          account_holder_name: hName || null,
          account_type: aType || null,
        }),
      });
      setBankData(res);
      if (triggerAlert && typeof res?.risk_score === "number") {
        await triggerLookupRiskAlert({
          risk_score: res.risk_score,
          recipient_name:
            res.account_holder_name && !res.account_holder_name.startsWith("Not Available")
              ? res.account_holder_name
              : `${bankObj.name} Account`,
          recipient_account_masked: res.masked_account || `****${acct.slice(-4)}`,
          dest_institution: bankObj.name,
          source_institution: "FraudShield Bank Check",
          location_label: "Dhaka, Bangladesh",
        });
      }
    } catch (err: any) {
      setError(err.message || "Bank account verification failed.");
    } finally {
      setLoadingBank(false);
    }
  };

  useEffect(() => {
    lookupBank("brac_bank", "100234567890", "", "Savings Account");
  }, []);

  const generateAiSummary = async () => {
    if (!aiConsent) {
      setError("Please check the privacy consent box before generating an AI Intelligence Report.");
      return;
    }
    setError(null);
    setLoadingAi(true);
    try {
      const isPhone = activeTab === "phone" && phoneData;
      const payload = isPhone
        ? {
            subject_type: "phone",
            masked_identifier: `****${phoneData.profile.mobile_number.slice(-4)}`,
            risk_score: phoneData.risk_analysis.risk_score,
            risk_level: phoneData.risk_analysis.risk_level,
            verification_status: phoneData.profile.account_verification_status,
            factors: phoneData.risk_analysis.risk_factors,
            consent_granted: true,
          }
        : {
            subject_type: "bank",
            masked_identifier: bankData.masked_account,
            risk_score: bankData.risk_score,
            risk_level: bankData.risk_level,
            verification_status: bankData.account_verification_status,
            factors: bankData.risk_factors,
            consent_granted: true,
          };
      const res = await api.request<any>("/api/v1/recipient-intel/ai-report", {
        method: "POST",
        body: JSON.stringify(payload),
      });
      setAiReport(res);
    } catch (err: any) {
      setError(err.message || "Failed to generate AI report.");
    } finally {
      setLoadingAi(false);
    }
  };

  const exportReportJson = () => {
    const payload = activeTab === "phone" ? phoneData : bankData;
    if (!payload) return;
    const blob = new Blob([JSON.stringify({ generated_at: new Date().toISOString(), ai_report: aiReport, report: payload }, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `fraudshield_${activeTab}_intelligence_report.json`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const filteredBanks = BD_BANKS.filter((b) =>
    b.name.toLowerCase().includes(bankSearch.trim().toLowerCase())
  );
  const activeBankObj = BD_BANKS.find((b) => b.code === selectedBankCode) || BD_BANKS[0];

  const filteredPhoneTxs = (phoneData?.transaction_intelligence?.transactions || []).filter((tx: any) => {
    if (!txFilter.trim()) return true;
    const q = txFilter.toLowerCase();
    return (
      tx.tx_ref.toLowerCase().includes(q) ||
      tx.provider.toLowerCase().includes(q) ||
      tx.recipient_name.toLowerCase().includes(q) ||
      tx.location.toLowerCase().includes(q)
    );
  });

  return (
    <div className="space-y-5">
      {/* Header + Demo Mode Toggle */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="text-2xl font-bold text-white flex items-center gap-2">
          <FileSearch className="w-6 h-6 text-purple-400" />
          <span>Recipient Risk Lookup</span>
        </h1>

        <div className="flex flex-wrap items-center gap-2">
          <label className="inline-flex items-center gap-2 px-3 py-2 rounded-lg bg-[#0d1322] border border-[#1d2842] text-xs text-slate-200 cursor-pointer">
            <input
              type="checkbox"
              checked={demoMode}
              onChange={(e) => {
                const next = e.target.checked;
                setDemoMode(next);
                if (activeTab === "phone" && phoneInput.trim().length >= 6) {
                  lookupPhone(phoneInput, next);
                }
              }}
            />
            <span>Demo Mode</span>
          </label>
          <button
            type="button"
            onClick={exportReportJson}
            className="px-3 py-2 rounded-lg bg-[#141c30] hover:bg-[#1c2742] border border-[#243252] text-xs font-medium text-slate-200 flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5 text-blue-400" />
            <span>Export JSON</span>
          </button>
        </div>
      </div>

      {pdfNotice && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/35 text-xs text-emerald-300 flex items-center justify-between gap-2">
          <span>{pdfNotice}</span>
          <button type="button" onClick={() => setPdfNotice(null)}>
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Unified Multi-Identifier Recipient Lookup Search Panel */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 sm:p-5 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-bold text-white flex items-center gap-2">
              <ShieldCheck className="w-4 h-4 text-[#a78bfa]" />
              <span>Unified Recipient Intelligence Lookup</span>
            </h2>
            <p className="text-[11px] text-slate-400 mt-0.5">
              Search by Phone, Bank Account, MFS Account, Transaction ID, or Recipient Reference ID before trusting a recipient.
            </p>
          </div>
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            runUnifiedLookup();
          }}
          className="grid grid-cols-1 md:grid-cols-12 gap-2.5 text-xs"
        >
          <select
            value={unifiedType}
            onChange={(e) => setUnifiedType(e.target.value as any)}
            aria-label="Identifier type"
            data-testid="recipient-identifier-type"
            className="md:col-span-3 px-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-slate-200 font-medium"
          >
            <option value="phone">Recipient Phone Number</option>
            <option value="bank_account">Bank Account Number</option>
            <option value="mfs_account">MFS Account Number</option>
            <option value="transaction_id">Transaction ID</option>
            <option value="recipient_ref">Recipient Reference ID</option>
          </select>

          {(unifiedType === "bank_account" || unifiedType === "mfs_account") && (
            <input
              type="text"
              value={unifiedProvider}
              onChange={(e) => setUnifiedProvider(e.target.value)}
              placeholder={unifiedType === "mfs_account" ? "Provider (bKash, Nagad...)" : "Bank Name (Optional)"}
              className="md:col-span-2 px-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
            />
          )}

          <div
            className={`relative ${
              unifiedType === "bank_account" || unifiedType === "mfs_account"
                ? "md:col-span-4"
                : "md:col-span-6"
            }`}
          >
            <Search className="w-4 h-4 text-slate-500 absolute start-3 top-2.5" />
            <input
              type="text"
              value={unifiedQuery}
              onChange={(e) => setUnifiedQuery(e.target.value)}
              data-testid="recipient-unified-input"
              placeholder={
                unifiedType === "phone"
                  ? "Enter phone (e.g. 01999884433 or 01782670589)"
                  : unifiedType === "bank_account"
                  ? "Enter bank account number (e.g. 100234567890)"
                  : unifiedType === "mfs_account"
                  ? "Enter MFS wallet number"
                  : unifiedType === "transaction_id"
                  ? "Enter Transaction Reference (e.g. TX-...)"
                  : "Enter Recipient Ref ID (e.g. RCP-...)"
              }
              className="w-full ps-9 pe-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white font-mono focus:outline-none focus:border-purple-500"
            />
          </div>

          <div className="md:col-span-3 flex items-center gap-2">
            <button
              type="submit"
              disabled={unifiedLoading}
              data-testid="recipient-unified-search-btn"
              className="flex-1 px-3.5 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold inline-flex items-center justify-center gap-1.5 disabled:opacity-50"
            >
              {unifiedLoading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
              <span>{unifiedLoading ? "Searching..." : "Search"}</span>
            </button>
            <button
              type="button"
              onClick={handleClearUnified}
              data-testid="recipient-unified-clear-btn"
              className="px-3 py-2 rounded-lg bg-[#141c30] hover:bg-[#1c2742] border border-[#243252] text-slate-200 font-medium"
            >
              Clear
            </button>
          </div>
        </form>

        {/* Unified Recipient Intelligence Profile & Analysis Result */}
        {unifiedResult && (
          <div className="space-y-4 pt-3 border-t border-[#182238]" data-testid="unified-lookup-result">
            {unifiedResult.risk_analysis?.critical_warning && (
              <div className="p-3.5 rounded-xl bg-red-500/12 border border-red-500/45 text-xs text-red-300 flex items-start gap-2.5">
                <ShieldAlert className="w-5 h-5 text-red-400 shrink-0 mt-0.5" />
                <div>
                  <div className="font-bold text-sm">
                    CRITICAL RISK WARNING ({Math.round(unifiedResult.risk_analysis.risk_score)}% — Critical Risk 80–100%)
                  </div>
                  <p className="mt-0.5 leading-relaxed">
                    High-risk fraud signals or alerts were detected in authorized records. Verify identity independently before sending funds.
                  </p>
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
              {/* Recipient Intelligence Profile */}
              <div className="lg:col-span-7 bg-[#080c17] border border-[#1d2842] rounded-xl p-4 space-y-3 text-xs">
                <div className="flex flex-wrap items-center justify-between gap-2 border-b border-[#182238] pb-2.5">
                  <div>
                    <div className="font-mono text-purple-300 font-bold">
                      {unifiedResult.recipient_ref_id}
                    </div>
                    <div className="text-sm font-bold text-white">
                      {unifiedResult.profile?.account_holder_label || "Insufficient Information"}
                    </div>
                  </div>
                  <span
                    className={`px-2.5 py-1 rounded-full text-[11px] font-bold border ${
                      unifiedResult.risk_analysis?.evidence_status === "Verified Fraud Incident"
                        ? "bg-red-500/15 border-red-500/40 text-red-300"
                        : unifiedResult.risk_analysis?.evidence_status === "Suspicious Activity"
                        ? "bg-orange-500/15 border-orange-500/40 text-orange-300"
                        : unifiedResult.risk_analysis?.evidence_status === "Unverified Report"
                        ? "bg-amber-500/15 border-amber-500/40 text-amber-300"
                        : "bg-slate-800 border-slate-700 text-slate-300"
                    }`}
                  >
                    {unifiedResult.risk_analysis?.evidence_status || "No Recorded Information"}
                  </span>
                </div>

                {unifiedResult.insufficient_information ? (
                  <div className="p-4 rounded-lg bg-[#0d1322] border border-[#1d2842] text-slate-300 space-y-1.5">
                    <div className="font-bold text-white">Insufficient Information</div>
                    <p>{unifiedResult.risk_analysis?.explanation}</p>
                  </div>
                ) : null}

                <div className="grid grid-cols-2 sm:grid-cols-3 gap-2.5">
                  <div className="p-2.5 rounded-lg bg-[#0d1322] border border-[#1a243d]">
                    <span className="text-slate-400 text-[10.5px] block">Masked Phone</span>
                    <span className="font-mono text-white font-semibold">
                      {unifiedResult.profile?.masked_phone}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#0d1322] border border-[#1a243d]">
                    <span className="text-slate-400 text-[10.5px] block">Masked Account</span>
                    <span className="font-mono text-white font-semibold">
                      {unifiedResult.profile?.masked_account}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#0d1322] border border-[#1a243d]">
                    <span className="text-slate-400 text-[10.5px] block">Provider</span>
                    <span className="text-white font-semibold truncate block">
                      {unifiedResult.profile?.financial_provider}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#0d1322] border border-[#1a243d]">
                    <span className="text-slate-400 text-[10.5px] block">Recorded Tx</span>
                    <span className="text-white font-bold">
                      {unifiedResult.profile?.recorded_transactions_count ?? 0}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#0d1322] border border-[#1a243d]">
                    <span className="text-slate-400 text-[10.5px] block">Suspicious Tx</span>
                    <span className="text-red-400 font-bold">
                      {unifiedResult.profile?.suspicious_transactions_count ?? 0}
                    </span>
                  </div>
                  <div className="p-2.5 rounded-lg bg-[#0d1322] border border-[#1a243d]">
                    <span className="text-slate-400 text-[10.5px] block">Previous Alerts</span>
                    <span className="text-amber-300 font-bold">
                      {unifiedResult.profile?.previous_alerts_count ?? 0}
                    </span>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 pt-1">
                  <span>
                    First Activity:{" "}
                    <strong className="text-slate-200">
                      {unifiedResult.profile?.first_activity_at
                        ? formatLocalDateTime(unifiedResult.profile.first_activity_at)
                        : "Insufficient Information"}
                    </strong>
                  </span>
                  <span>
                    Recent Activity:{" "}
                    <strong className="text-slate-200">
                      {unifiedResult.profile?.recent_activity_at
                        ? formatLocalDateTime(unifiedResult.profile.recent_activity_at)
                        : "Insufficient Information"}
                    </strong>
                  </span>
                </div>

                {unifiedResult.profile?.associated_devices?.length > 0 && (
                  <div className="text-[11px] text-slate-300">
                    <span className="text-slate-400">Recorded Devices: </span>
                    {unifiedResult.profile.associated_devices
                      .map((d: any) => `${d.device_label} (${d.os})`)
                      .join(", ")}
                  </div>
                )}

                {unifiedResult.profile?.related_incident_refs?.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-[10.5px]">
                    <span className="text-slate-400">Related Incidents:</span>
                    {unifiedResult.profile.related_incident_refs.map((ref: string) => (
                      <span
                        key={ref}
                        className="px-2 py-0.5 rounded bg-[#141c30] border border-[#243252] font-mono text-blue-300"
                      >
                        {ref}
                      </span>
                    ))}
                  </div>
                )}
              </div>

              {/* Risk Score, Factors, Precautions & PDF Download */}
              <div className="lg:col-span-5 bg-[#080c17] border border-[#1d2842] rounded-xl p-4 flex flex-col justify-between gap-3 text-xs">
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-bold text-white uppercase tracking-wider text-[11px]">
                      Recipient Risk Analysis
                    </span>
                    <span
                      className={`px-2.5 py-0.5 rounded-full font-bold text-[11px] border ${
                        unifiedResult.risk_analysis?.critical_warning
                          ? "bg-red-500/15 border-red-500/40 text-red-400"
                          : "bg-indigo-500/15 border-indigo-500/40 text-indigo-300"
                      }`}
                    >
                      {Math.round(unifiedResult.risk_analysis?.risk_score || 0)}% ·{" "}
                      {unifiedResult.risk_analysis?.risk_classification}
                    </span>
                  </div>

                  <p className="text-slate-300 leading-relaxed">
                    {unifiedResult.risk_analysis?.explanation}
                  </p>

                  {unifiedResult.risk_analysis?.risk_factors?.length > 0 && (
                    <div className="space-y-1.5 max-h-32 overflow-y-auto">
                      {unifiedResult.risk_analysis.risk_factors.map((rf: any, i: number) => (
                        <div
                          key={i}
                          className="p-2 rounded-lg bg-[#0d1322] border border-[#1a243d] text-[11px]"
                        >
                          <div className="font-semibold text-white flex justify-between gap-2">
                            <span>{rf.factor}</span>
                            <span className="text-purple-300 font-mono">{rf.source}</span>
                          </div>
                          <div className="text-slate-400 mt-0.5">{rf.explanation}</div>
                        </div>
                      ))}
                    </div>
                  )}

                  {unifiedResult.risk_analysis?.recommended_precautions?.length > 0 && (
                    <ul className="list-disc ps-4 space-y-0.5 text-[11px] text-slate-300">
                      {unifiedResult.risk_analysis.recommended_precautions.map(
                        (p: string, idx: number) => (
                          <li key={idx}>{p}</li>
                        )
                      )}
                    </ul>
                  )}
                </div>

                <div className="pt-2 border-t border-[#182238] space-y-1.5">
                  <button
                    type="button"
                    disabled={!unifiedResult.pdf_report_eligibility?.eligible || pdfDownloading}
                    onClick={handleDownloadRecipientPdf}
                    data-testid="recipient-download-pdf-btn"
                    className="w-full py-2.5 px-3 rounded-xl bg-gradient-to-r from-[#5b3ec4] to-[#e11d48] hover:brightness-110 disabled:opacity-45 text-white font-semibold inline-flex items-center justify-center gap-2"
                  >
                    {pdfDownloading ? (
                      <Loader2 className="w-4 h-4 animate-spin" />
                    ) : (
                      <Download className="w-4 h-4" />
                    )}
                    <span>
                      {pdfDownloading
                        ? "Generating Evidence PDF..."
                        : "Download Fraud Incident Report (PDF)"}
                    </span>
                  </button>
                  {!unifiedResult.pdf_report_eligibility?.eligible && (
                    <p className="text-[10.5px] text-slate-400 text-center">
                      {unifiedResult.pdf_report_eligibility?.reason}
                    </p>
                  )}
                </div>
              </div>
            </div>
          </div>
        )}
      </div>

      {/* Mode Tabs + Judge Scenarios */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex p-1 rounded-lg bg-[#080c17] border border-[#1d2842]">
            <button
              type="button"
              onClick={() => setActiveTab("phone")}
              className={`px-4 py-2 rounded-md text-xs font-semibold flex items-center gap-2 transition-colors ${
                activeTab === "phone" ? "bg-[#2e2259] text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <Phone className="w-3.5 h-3.5" />
              <span>Phone Lookup</span>
            </button>
            <button
              type="button"
              onClick={() => setActiveTab("bank")}
              className={`px-4 py-2 rounded-md text-xs font-semibold flex items-center gap-2 transition-colors ${
                activeTab === "bank" ? "bg-[#2e2259] text-white" : "text-slate-400 hover:text-white"
              }`}
            >
              <Landmark className="w-3.5 h-3.5" />
              <span>Bank Account Lookup</span>
            </button>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-[11px]">
            <span className="text-slate-400 font-semibold">Presets:</span>
            {JUDGE_SCENARIOS.map((sc) => (
              <button
                key={sc.id}
                type="button"
                onClick={() => {
                  setDemoMode(true);
                  if (activeTab === "phone") {
                    setPhoneInput(sc.phone);
                    lookupPhone(sc.phone, true, true);
                  } else {
                    setSelectedBankCode(sc.bankCode);
                    setAccountNumber(sc.account);
                    lookupBank(sc.bankCode, sc.account, "", accountType, true);
                  }
                }}
                className={`px-2.5 py-1 rounded-md border font-semibold ${sc.cls}`}
              >
                {sc.label}
              </button>
            ))}
          </div>
        </div>

        {/* Tab 1 Search Bar + Team Demo Profiles */}
        {activeTab === "phone" && (
          <div className="space-y-3 pt-2 border-t border-[#182238]">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                lookupPhone(phoneInput, demoMode, true);
              }}
              className="flex flex-wrap items-center gap-2"
            >
              <div className="relative flex-1 min-w-[260px]">
                <Search className="w-4 h-4 text-slate-500 absolute left-3 top-2.5" />
                <input
                  type="text"
                  value={phoneInput}
                  onChange={(e) => setPhoneInput(e.target.value)}
                  placeholder="Enter BD mobile number (01XXXXXXXXX or +8801XXXXXXXXX)"
                  className="w-full pl-9 pr-3 py-2 rounded-lg bg-[#080c17] border border-[#243252] text-xs text-white font-mono focus:outline-none focus:border-purple-500"
                />
              </div>
              <button
                type="submit"
                disabled={loadingPhone}
                className="px-4 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-xs font-semibold text-white"
              >
                {loadingPhone ? "Analyzing..." : "Inspect"}
              </button>
            </form>
          </div>
        )}

        {/* Tab 2: Bank Account Verification Form */}
        {activeTab === "bank" && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              lookupBank(selectedBankCode, accountNumber, holderName, accountType, true);
            }}
            className="grid grid-cols-1 md:grid-cols-12 gap-3 pt-2 border-t border-[#182238] text-xs"
          >
            <div className="md:col-span-4 space-y-1.5">
              <label className="text-slate-400 block">Bank</label>
              <input
                type="text"
                value={bankSearch}
                onChange={(e) => setBankSearch(e.target.value)}
                placeholder="Filter bank..."
                className="w-full px-3 py-1.5 rounded-lg bg-[#080c17] border border-[#1d2842] text-white mb-1"
              />
              <div className="flex items-center gap-2">
                <InstitutionLogo code={activeBankObj.code} name={activeBankObj.name} />
                <select
                  value={selectedBankCode}
                  onChange={(e) => setSelectedBankCode(e.target.value)}
                  className="flex-1 px-3 py-2 rounded-lg bg-[#080c17] border border-[#243252] text-white"
                >
                  {filteredBanks.map((b) => (
                    <option key={b.code} value={b.code}>
                      {b.name}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="md:col-span-3 space-y-1.5">
              <label className="text-slate-400 block">Account Number</label>
              <input
                type="text"
                required
                value={accountNumber}
                onChange={(e) => setAccountNumber(e.target.value)}
                placeholder="e.g. 100234567890"
                className="w-full px-3 py-2 rounded-lg bg-[#080c17] border border-[#243252] text-white font-mono"
              />
            </div>

            <div className="md:col-span-3 space-y-1.5">
              <label className="text-slate-400 block">Holder &amp; Type</label>
              <input
                type="text"
                value={holderName}
                onChange={(e) => setHolderName(e.target.value)}
                placeholder="Account holder (optional)"
                className="w-full px-3 py-1.5 rounded-lg bg-[#080c17] border border-[#1d2842] text-white mb-1"
              />
              <select
                value={accountType}
                onChange={(e) => setAccountType(e.target.value)}
                className="w-full px-3 py-1.5 rounded-lg bg-[#080c17] border border-[#1d2842] text-slate-200"
              >
                <option>Savings Account</option>
                <option>Current Account</option>
                <option>Merchant Current</option>
                <option>Corporate Account</option>
              </select>
            </div>

            <div className="md:col-span-2 flex items-end">
              <button
                type="submit"
                disabled={loadingBank}
                className="w-full py-2.5 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold"
              >
                {loadingBank ? "Verifying..." : "Verify"}
              </button>
            </div>
          </form>
        )}
      </div>

      {error && (
        <div className="p-3 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
          {error}
        </div>
      )}

      {/* ==================== PHONE NUMBER INTELLIGENCE REPORT ==================== */}
      {activeTab === "phone" && phoneData && (
        <div className="space-y-4">
          {/* Top 4-Panel Grid: Profile + Risk Gauge + Map + Risk Breakdown */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
            {/* Recipient Profile */}
            <div className="lg:col-span-5 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
                  <User className="w-4 h-4 text-purple-400" />
                  Recipient Profile
                </span>
                {phoneData.profile.is_demo_data ? (
                  <span className="px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 text-[10px] font-semibold">
                    DEMO DATA (CONSENTED)
                  </span>
                ) : (
                  <span className="px-2 py-0.5 rounded bg-blue-500/15 border border-blue-500/30 text-blue-300 text-[10px] font-semibold">
                    LIVE FORMAT CHECK
                  </span>
                )}
              </div>

              <div className="grid grid-cols-2 gap-3 bg-[#080c17] p-3.5 rounded-lg border border-[#182238] text-xs">
                <div>
                  <div className="text-slate-400">Mobile Number</div>
                  <div className="font-mono font-bold text-blue-300 mt-0.5">
                    {phoneData.profile.mobile_number}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400">Verified Name</div>
                  <div className="font-bold text-white mt-0.5">{phoneData.profile.verified_name}</div>
                </div>
                <div>
                  <div className="text-slate-400">Age (Consented)</div>
                  <div className="text-slate-200 mt-0.5">{phoneData.profile.age}</div>
                </div>
                <div>
                  <div className="text-slate-400">Network Operator</div>
                  <div className="text-emerald-300 font-semibold mt-0.5">
                    {phoneData.profile.mobile_operator}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400">Number Validation</div>
                  <div className="mt-0.5">
                    {phoneData.profile.format_valid ? (
                      <span className="text-emerald-400 font-semibold">Valid BD Format</span>
                    ) : (
                      <span className="text-red-400 font-semibold">Invalid Format</span>
                    )}
                  </div>
                </div>
                <div>
                  <div className="text-slate-400">Account Verification</div>
                  <div className="font-semibold text-white mt-0.5">
                    {phoneData.profile.account_verification_status}
                  </div>
                </div>
                <div className="col-span-2">
                  <div className="text-slate-400">Address / Region</div>
                  <div className="text-slate-200 mt-0.5">
                    {phoneData.profile.address} ({phoneData.profile.city})
                  </div>
                </div>
                <div className="col-span-2 text-[11px] text-slate-400 border-t border-[#182238] pt-2">
                  <strong className="text-slate-300">Public Risk Info:</strong>{" "}
                  {phoneData.profile.public_risk_info}
                </div>
              </div>
              <div className="text-[10.5px] text-slate-500 flex items-center gap-1">
                <Clock className="w-3 h-3" />
                <span>Last Checked: {formatLocalDateTime(phoneData.profile.last_verified_at, undefined, true)}</span>
              </div>
            </div>

            {/* Risk Score Gauge & Breakdown */}
            <div className="lg:col-span-4 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex flex-col justify-between space-y-3">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Recipient Risk Analysis
              </div>
              <div className="h-36">
                <RiskGauge
                  score={phoneData.risk_analysis.risk_score}
                  riskLevel={phoneData.risk_analysis.risk_level}
                />
              </div>
              <div className="space-y-2 pt-2 border-t border-[#182238]">
                {phoneData.risk_analysis.risk_factors.map((f: any) => (
                  <div key={f.factor} className="text-[11px] space-y-1">
                    <div className="flex justify-between text-slate-300">
                      <span>{f.factor}</span>
                      <span className="font-mono text-white">{f.score}%</span>
                    </div>
                    <div className="w-full h-1.5 rounded-full bg-[#151e33] overflow-hidden">
                      <div
                        className={`h-full rounded-full ${
                          f.severity === "high"
                            ? "bg-red-500"
                            : f.severity === "medium"
                            ? "bg-orange-500"
                            : "bg-emerald-500"
                        }`}
                        style={{ width: `${Math.max(4, Math.min(100, f.score))}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>
              <div className="text-[11px] p-2.5 rounded bg-[#080c17] border border-[#182238] text-slate-300">
                <strong className="text-white">Recommendation:</strong>{" "}
                {phoneData.risk_analysis.recommended_action}
              </div>
            </div>

            {/* Google Maps Location Preview */}
            <div className="lg:col-span-3 bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 flex flex-col justify-between space-y-3">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Location Context
              </div>
              <GoogleGeoMap
                latitude={phoneData.profile.latitude}
                longitude={phoneData.profile.longitude}
                city={phoneData.profile.city.split(",")[0]}
                region={phoneData.profile.city}
                country="Bangladesh"
                ipAddress={phoneData.profile.mobile_number}
                riskLevel={phoneData.risk_analysis.risk_level}
              />
              <div className="text-[10.5px] text-slate-400">
                Confidence: <strong className="text-white">{phoneData.risk_analysis.confidence}%</strong>{" "}
                · Complaints: <strong className="text-white">{phoneData.risk_analysis.complaints_count}</strong>
              </div>
            </div>
          </div>

          {/* Recipient Transaction Intelligence */}
          <div className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Transaction History
              </h3>
              <input
                type="text"
                value={txFilter}
                onChange={(e) => setTxFilter(e.target.value)}
                placeholder="Filter..."
                className="px-3 py-1.5 rounded-lg bg-[#080c17] border border-[#1d2842] text-xs text-white"
              />
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div className="p-3 rounded-lg bg-[#080c17] border border-[#182238]">
                <div className="text-slate-400">Transactions</div>
                <div className="text-base font-bold text-white mt-0.5">
                  {phoneData.transaction_intelligence.total_transactions}
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[#080c17] border border-[#182238]">
                <div className="text-slate-400">Total Volume</div>
                <div className="text-base font-bold text-blue-300 mt-0.5">
                  BDT {phoneData.transaction_intelligence.total_volume.toLocaleString()}
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[#080c17] border border-[#182238]">
                <div className="text-slate-400">Suspicious Links</div>
                <div className="text-base font-bold text-red-400 mt-0.5">
                  {phoneData.transaction_intelligence.suspicious_relationships}
                </div>
              </div>
              <div className="p-3 rounded-lg bg-[#080c17] border border-[#182238]">
                <div className="text-slate-400">Previous Recipients</div>
                <div className="text-xs font-semibold text-slate-200 mt-1 truncate">
                  {phoneData.transaction_intelligence.previous_recipients.join(", ") || "None"}
                </div>
              </div>
            </div>

            <div className="overflow-x-auto rounded-lg border border-[#182238] bg-[#080c17]">
              <table className="w-full text-left text-xs">
                <thead className="border-b border-[#182238] text-slate-400">
                  <tr>
                    <th className="px-3 py-2.5">Ref &amp; Origin</th>
                    <th className="px-3 py-2.5">Date &amp; Time</th>
                    <th className="px-3 py-2.5">Sender &rarr; Recipient</th>
                    <th className="px-3 py-2.5">Method / Provider</th>
                    <th className="px-3 py-2.5">Location</th>
                    <th className="px-3 py-2.5">Amount</th>
                    <th className="px-3 py-2.5">Risk</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[#141d33]">
                  {filteredPhoneTxs.map((tx: any) => (
                    <tr key={tx.tx_ref} className="hover:bg-[#11192e]">
                      <td className="px-3 py-2.5 font-mono text-blue-300">
                        <div>{tx.tx_ref}</div>
                        <span className="text-[9.5px] px-1.5 py-0.5 rounded bg-amber-500/15 text-amber-300">
                          {tx.data_origin}
                        </span>
                      </td>
                      <td className="px-3 py-2.5 text-slate-300">
                        <div>{tx.date}</div>
                        <div className="text-[10.5px] text-slate-500">{tx.time}</div>
                      </td>
                      <td className="px-3 py-2.5 text-slate-200">
                        <div>
                          {tx.sender_masked} &rarr; {tx.recipient_masked}
                        </div>
                        <div className="text-[10.5px] text-slate-400">{tx.recipient_name}</div>
                      </td>
                      <td className="px-3 py-2.5 text-slate-300">
                        <div>{tx.payment_method}</div>
                        <div className="text-[10.5px] text-slate-400">{tx.provider}</div>
                      </td>
                      <td className="px-3 py-2.5 text-slate-300">{tx.location}</td>
                      <td className="px-3 py-2.5 font-semibold text-white">
                        {tx.currency} {Number(tx.amount).toLocaleString()}
                        <div className="text-[10.5px] font-normal text-slate-400">{tx.status}</div>
                      </td>
                      <td className="px-3 py-2.5">
                        <span
                          className={`px-2 py-0.5 rounded font-semibold ${
                            tx.risk_score >= 70
                              ? "bg-red-500/15 text-red-400"
                              : tx.risk_score >= 31
                              ? "bg-orange-500/15 text-orange-400"
                              : "bg-emerald-500/15 text-emerald-400"
                          }`}
                        >
                          {tx.risk_score}%
                        </span>
                      </td>
                    </tr>
                  ))}
                  {filteredPhoneTxs.length === 0 && (
                    <tr>
                      <td colSpan={7} className="px-4 py-6 text-center text-slate-500">
                        No transactions found.
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}

      {/* ==================== BANK ACCOUNT VERIFICATION REPORT ==================== */}
      {activeTab === "bank" && bankData && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-7 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <InstitutionLogo code={bankData.bank_code} name={bankData.bank_name} />
                <div>
                  <h3 className="text-base font-bold text-white">{bankData.bank_name}</h3>
                  <div className="text-xs font-mono text-blue-300">
                    Account: {bankData.masked_account} · {bankData.account_type}
                  </div>
                </div>
              </div>
              <span
                className={`px-3 py-1 rounded-md text-xs font-bold border ${
                  bankData.account_verification_status === "Verified"
                    ? "bg-emerald-500/15 border-emerald-500/35 text-emerald-300"
                    : bankData.account_verification_status === "Pending Verification"
                    ? "bg-orange-500/15 border-orange-500/35 text-orange-300"
                    : "bg-red-500/15 border-red-500/35 text-red-300"
                }`}
              >
                {bankData.account_verification_status}
              </span>
            </div>

            <div className="grid grid-cols-2 gap-3 bg-[#080c17] p-4 rounded-lg border border-[#182238] text-xs">
              <div>
                <div className="text-slate-400">Account Holder</div>
                <div className="font-bold text-white mt-0.5">{bankData.account_holder_name}</div>
              </div>
              <div>
                <div className="text-slate-400">Verification Timestamp</div>
                <div className="text-slate-200 mt-0.5">
                  {formatLocalDateTime(bankData.verified_at, undefined, true)}
                </div>
              </div>
            </div>

            <div className="space-y-2">
              <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
                Risk Indicators
              </div>
              {bankData.risk_indicators.map((ind: string) => (
                <div
                  key={ind}
                  className="p-2.5 rounded-lg bg-[#080c17] border border-[#182238] text-xs text-slate-300 flex items-center gap-2"
                >
                  <Building2 className="w-3.5 h-3.5 text-blue-400 shrink-0" />
                  <span>{ind}</span>
                </div>
              ))}
            </div>
          </div>

          <div className="lg:col-span-5 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 space-y-3">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-300">
              Bank Account Risk Score
            </div>
            <div className="h-36">
              <RiskGauge score={bankData.risk_score} riskLevel={bankData.risk_level} />
            </div>
            <div className="space-y-2 pt-2 border-t border-[#182238]">
              {bankData.risk_factors.map((f: any) => (
                <div key={f.factor} className="text-[11px] space-y-1">
                  <div className="flex justify-between text-slate-300">
                    <span>{f.factor}</span>
                    <span className="font-mono text-white">{f.score}%</span>
                  </div>
                  <div className="w-full h-1.5 rounded-full bg-[#151e33] overflow-hidden">
                    <div
                      className={`h-full rounded-full ${
                        f.severity === "high"
                          ? "bg-red-500"
                          : f.severity === "medium"
                          ? "bg-orange-500"
                          : "bg-emerald-500"
                      }`}
                      style={{ width: `${Math.max(4, Math.min(100, f.score))}%` }}
                    />
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {/* ==================== EVIDENCE SOURCES + AI INTELLIGENCE REPORT ==================== */}
      {(phoneData || bankData) && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          {/* Evidence & Source Transparency Table */}
          <div className="lg:col-span-7 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 space-y-3">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
              <ShieldCheck className="w-4 h-4 text-emerald-400" />
              <span>Evidence &amp; Source Transparency</span>
            </div>
            <div className="space-y-2">
              {((activeTab === "phone" ? phoneData?.evidence_sources : bankData?.evidence_sources) || []).map(
                (src: any) => (
                  <div
                    key={src.source_name}
                    className="p-3 rounded-lg bg-[#080c17] border border-[#182238] text-xs space-y-1"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-bold text-white">{src.source_name}</span>
                      <span className="px-2 py-0.5 rounded bg-purple-500/15 text-purple-300 text-[10px] font-semibold">
                        {src.source_type}
                      </span>
                    </div>
                    <div className="text-slate-400">
                      Status: <strong className="text-slate-200">{src.verification_status}</strong> ·
                      Confidence: <strong className="text-slate-200">{src.confidence}</strong>
                    </div>
                    <div className="text-[11px] text-slate-400">{src.details}</div>
                  </div>
                )
              )}
            </div>
          </div>

          {/* Consent-Gated AI Intelligence Report (OpenAI + Explainable Fallback) */}
          <div className="lg:col-span-5 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 space-y-3">
            <div className="text-xs font-bold uppercase tracking-wider text-slate-300 flex items-center gap-1.5">
              <Sparkles className="w-4 h-4 text-purple-400" />
              <span>AI Intelligence Report (Consent-Gated)</span>
            </div>

            <label className="flex items-start gap-2 text-[11px] text-slate-300 bg-[#080c17] p-3 rounded-lg border border-[#182238] cursor-pointer">
              <input
                type="checkbox"
                checked={aiConsent}
                onChange={(e) => setAiConsent(e.target.checked)}
                className="mt-0.5"
              />
              <span>
                I explicitly authorize generating an AI summary using masked risk signals only (no raw phone/bank numbers sent externally without consent).
              </span>
            </label>

            <button
              type="button"
              disabled={loadingAi}
              onClick={generateAiSummary}
              className="w-full py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-xs font-semibold text-white flex items-center justify-center gap-1.5"
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>{loadingAi ? "Generating AI Summary..." : "Generate AI Intelligence Report"}</span>
            </button>

            {aiReport ? (
              <div className="p-3.5 rounded-lg bg-[#080c17] border border-purple-500/30 text-xs space-y-2">
                <div className="text-[10.5px] font-semibold text-purple-300">{aiReport.source_type}</div>
                <p className="text-slate-200 whitespace-pre-line leading-relaxed">{aiReport.summary}</p>
                <div className="text-[10px] text-amber-300/90 border-t border-[#182238] pt-2">
                  {aiReport.disclaimer}
                </div>
              </div>
            ) : (
              <div className="text-[11px] text-slate-500 text-center py-3">
                Check consent above and click Generate to produce an explainable AI summary.
              </div>
            )}
          </div>
        </div>
      )}

      {/* Recipient Search History Panel */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 sm:p-5 space-y-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="font-bold text-white uppercase tracking-wider flex items-center gap-2">
            <History className="w-4 h-4 text-purple-400" />
            <span>Recipient Search History ({searchHistory.length})</span>
          </div>
          {searchHistory.length > 0 && (
            <button
              type="button"
              onClick={handleClearSearchHistory}
              className="px-2.5 py-1 rounded-lg bg-red-500/12 hover:bg-red-500/22 border border-red-500/30 text-red-300 text-[11px] font-semibold inline-flex items-center gap-1"
            >
              <Trash2 className="w-3 h-3" />
              <span>Clear History</span>
            </button>
          )}
        </div>

        {searchHistory.length === 0 ? (
          <div className="p-4 text-center text-slate-400 bg-[#080c17] rounded-lg border border-[#1a243d]">
            No recipient searches recorded yet.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-lg border border-[#1a243d]">
            <table className="w-full text-left text-xs">
              <thead className="bg-[#080c17] border-b border-[#1d2842] text-slate-400">
                <tr>
                  <th className="px-3 py-2.5">Date &amp; Time</th>
                  <th className="px-3 py-2.5">Search Type</th>
                  <th className="px-3 py-2.5">Masked Identifier</th>
                  <th className="px-3 py-2.5">Result Status</th>
                  <th className="px-3 py-2.5">Risk Classification</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-[#161f33]">
                {searchHistory.map((h) => (
                  <tr key={h.id} className="hover:bg-[#131b30]">
                    <td className="px-3 py-2.5 text-slate-400">
                      {h.created_at ? formatLocalDateTime(h.created_at) : "—"}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-purple-300">{h.search_type}</td>
                    <td className="px-3 py-2.5 font-mono text-white">
                      {h.masked_identifier}{" "}
                      {h.recipient_ref_id ? (
                        <span className="text-[10.5px] text-slate-400">({h.recipient_ref_id})</span>
                      ) : null}
                    </td>
                    <td className="px-3 py-2.5 text-slate-200">{h.evidence_status}</td>
                    <td className="px-3 py-2.5">
                      {h.risk_classification ? (
                        <span
                          className={`px-2 py-0.5 rounded text-[10.5px] font-semibold ${
                            (h.risk_score ?? 0) >= 80
                              ? "bg-red-500/15 text-red-400"
                              : "bg-indigo-500/15 text-indigo-300"
                          }`}
                        >
                          {h.risk_score != null ? `${Math.round(h.risk_score)}% · ` : ""}
                          {h.risk_classification}
                        </span>
                      ) : (
                        <span className="text-slate-400">Insufficient Info</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
};
