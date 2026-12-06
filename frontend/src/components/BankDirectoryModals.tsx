import React, { useState } from "react";
import {
  CheckCircle2,
  ExternalLink,
  KeyRound,
  Lock,
  ShieldAlert,
  ShieldCheck,
  Upload,
  X,
} from "lucide-react";
import { api } from "../services/api";
import {
  ConnectedAccount,
  DirectoryInstitution,
  OAuthAuthorizeChallenge,
} from "../types/connectors";
import { InstitutionLogo } from "./InstitutionLogo";
import { formatLocalDateTime } from "../utils/dateTime";

/* ============================================================================
   1. VERIFIED BANK DETAILS MODAL
   ============================================================================ */
export const InstitutionDetailsModal: React.FC<{
  institution: DirectoryInstitution;
  onClose: () => void;
  onConnect: (inst: DirectoryInstitution) => void;
  onUploadStatement: (inst: DirectoryInstitution) => void;
}> = ({ institution, onClose, onConnect, onUploadStatement }) => {
  const { provider } = institution;

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-2xl bg-[#0d1322] border border-[#263457] rounded-2xl p-5 sm:p-6 space-y-4 max-h-[88vh] overflow-y-auto shadow-2xl">
        <div className="flex items-start justify-between gap-3 pb-3 border-b border-[#1c2640]">
          <div className="flex items-center gap-3.5 min-w-0">
            <InstitutionLogo
              code={institution.legacy_code}
              logoSource={institution.logo_source}
              logoVerified={institution.logo_verified}
              name={institution.official_name}
              size="lg"
            />
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h3 className="text-base sm:text-lg font-bold text-white">{institution.official_name}</h3>
                <span className="px-2 py-0.5 rounded bg-[#18223d] border border-[#2a3b66] text-[10.5px] font-mono text-sky-300">
                  {institution.short_name}
                </span>
              </div>
              <div className="text-xs text-slate-400 mt-0.5">
                {institution.country_flag} {institution.country_name} · {institution.institution_type}
              </div>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close institution details"
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-[#1a243e]"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Verified Info Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
          <div className="p-3 rounded-xl bg-[#080c17] border border-[#1a243d] space-y-1">
            <div className="text-[10.5px] uppercase tracking-wider text-slate-400">Official Website</div>
            <a
              href={institution.official_website}
              target="_blank"
              rel="noopener noreferrer"
              className="text-sky-400 hover:text-sky-300 inline-flex items-center gap-1 break-all"
            >
              <span>{institution.official_website}</span>
              <ExternalLink className="w-3 h-3 shrink-0" />
            </a>
          </div>

          <div className="p-3 rounded-xl bg-[#080c17] border border-[#1a243d] space-y-1">
            <div className="text-[10.5px] uppercase tracking-wider text-slate-400">Official Support &amp; Contact</div>
            <a
              href={institution.support_website}
              target="_blank"
              rel="noopener noreferrer"
              className="text-purple-300 hover:text-purple-200 inline-flex items-center gap-1 break-all"
            >
              <span>{institution.support_contact}</span>
              <ExternalLink className="w-3 h-3 shrink-0" />
            </a>
          </div>

          <div className="p-3 rounded-xl bg-[#080c17] border border-[#1a243d] space-y-1">
            <div className="text-[10.5px] uppercase tracking-wider text-slate-400">Available Account Types</div>
            <div className="flex flex-wrap gap-1.5 pt-0.5">
              {institution.account_types.map((t) => (
                <span key={t} className="px-2 py-0.5 rounded bg-[#141c33] text-[11px] text-slate-200 border border-[#243252]">
                  {t}
                </span>
              ))}
            </div>
          </div>

          <div className="p-3 rounded-xl bg-[#080c17] border border-[#1a243d] space-y-1">
            <div className="text-[10.5px] uppercase tracking-wider text-slate-400">Regulatory Verification Source</div>
            <a
              href={institution.official_data_source}
              target="_blank"
              rel="noopener noreferrer"
              className="text-emerald-300 hover:text-emerald-200 inline-flex items-center gap-1 break-all"
            >
              <span>Verified ({institution.last_verified_date})</span>
              <ExternalLink className="w-3 h-3 shrink-0" />
            </a>
          </div>
        </div>

        {/* Integration / Open Banking Status */}
        <div className="p-4 rounded-xl bg-[#090e1c] border border-[#202d4d] space-y-2 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-bold text-white flex items-center gap-1.5">
              <KeyRound className="w-4 h-4 text-purple-400" />
              <span>Integration &amp; Open Banking Availability</span>
            </span>
            <span
              className={`px-2.5 py-0.5 rounded-full text-[11px] font-semibold border ${
                institution.connectable
                  ? "bg-purple-500/15 border-purple-400/40 text-purple-200"
                  : "bg-amber-500/10 border-amber-500/30 text-amber-300"
              }`}
            >
              {provider.integration_status}
            </span>
          </div>

          <div className="grid grid-cols-2 sm:grid-cols-3 gap-2 pt-1 text-[11px]">
            <div className="px-2.5 py-1.5 rounded-lg bg-[#0d1428] border border-[#1c2848]">
              <span className="text-slate-400 block">Provider</span>
              <span className="text-slate-100 font-medium">{provider.provider_name}</span>
            </div>
            <div className="px-2.5 py-1.5 rounded-lg bg-[#0d1428] border border-[#1c2848]">
              <span className="text-slate-400 block">Open API / Sandbox</span>
              <span className="text-slate-100 font-medium">
                {provider.sandbox_availability ? "Sandbox Supported" : "Not Publicly Available"}
              </span>
            </div>
            <div className="px-2.5 py-1.5 rounded-lg bg-[#0d1428] border border-[#1c2848]">
              <span className="text-slate-400 block">Production OAuth</span>
              <span className="text-slate-100 font-medium">
                {provider.production_availability ? "Available" : "Pending Institutional License"}
              </span>
            </div>
          </div>

          <p className="text-slate-300 leading-relaxed pt-1">
            {provider.notes ||
              (institution.connectable
                ? "This institution supports FraudShield's Zero-Credential OAuth 2.0 / Sandbox consent flow. Authentication happens via authorized sandbox consent with no password or PIN storage."
                : "No authorized public Open Banking or third-party connection API is currently available for this institution. FraudShield never uses credential scraping—please upload an authorized bank statement instead.")}
          </p>

          {provider.documentation_url && (
            <a
              href={provider.documentation_url}
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex items-center gap-1 text-sky-400 hover:underline pt-0.5"
            >
              <span>Official Developer / Open Banking Docs</span>
              <ExternalLink className="w-3 h-3" />
            </a>
          )}
        </div>

        {/* Footer Actions */}
        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-[#1c2640]">
          <button
            type="button"
            onClick={() => {
              onClose();
              onUploadStatement(institution);
            }}
            className="px-3.5 py-2 rounded-lg bg-[#141c30] hover:bg-[#1c2742] border border-[#253356] text-xs font-semibold text-slate-200 inline-flex items-center gap-1.5"
          >
            <Upload className="w-3.5 h-3.5" />
            <span>Upload Statement</span>
          </button>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={onClose}
              className="px-3.5 py-2 rounded-lg bg-[#111829] text-xs text-slate-300 hover:text-white"
            >
              Close
            </button>
            {institution.connectable && institution.connection_status !== "Connected" && (
              <button
                type="button"
                onClick={() => {
                  onClose();
                  onConnect(institution);
                }}
                className="px-4 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-xs font-semibold text-white inline-flex items-center gap-1.5"
              >
                <ShieldCheck className="w-4 h-4" />
                <span>Connect Account</span>
              </button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
   2. ZERO-CREDENTIAL OAUTH 2.0 / SANDBOX CONSENT FLOW MODAL
   ============================================================================ */
export const OAuthConsentModal: React.FC<{
  institution: DirectoryInstitution;
  onClose: () => void;
  onSuccess: (msg: string) => Promise<void>;
}> = ({ institution, onClose, onSuccess }) => {
  const [step, setStep] = useState<"prepare" | "consent">("prepare");
  const [accountType, setAccountType] = useState(institution.account_types[0] || "Checking / Current");
  const [accountAlias, setAccountAlias] = useState("");
  const [challenge, setChallenge] = useState<OAuthAuthorizeChallenge | null>(null);
  const [selectedScopes, setSelectedScopes] = useState<string[]>(
    institution.provider.supported_scopes || ["Transaction History", "Account Statements"]
  );
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const toggleScope = (scope: string) => {
    setSelectedScopes((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope]
    );
  };

  const handleInitiate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const res = await api.request<OAuthAuthorizeChallenge>(
        `/api/v1/connectors/directory/${institution.institution_id}/authorize`,
        {
          method: "POST",
          body: JSON.stringify({
            account_type: accountType,
            account_label: accountAlias.trim() || undefined,
            requested_permissions: selectedScopes.length > 0 ? selectedScopes : ["Transaction History"],
          }),
        }
      );
      setChallenge(res);
      setStep("consent");
    } catch (err: any) {
      setError(err.message || "Unable to initiate authorization flow.");
    } finally {
      setBusy(false);
    }
  };

  const handleDecision = async (decision: "approve" | "reject") => {
    if (!challenge) return;
    setError(null);
    setBusy(true);
    try {
      await api.request(
        `/api/v1/connectors/directory/${institution.institution_id}/callback`,
        {
          method: "POST",
          body: JSON.stringify({
            state: challenge.state,
            decision,
            account_label: accountAlias.trim() || undefined,
            granted_permissions: selectedScopes.length > 0 ? selectedScopes : ["Transaction History"],
          }),
        }
      );
      onClose();
      if (decision === "approve") {
        await onSuccess(
          `${institution.official_name} authorized (${challenge.is_sandbox ? "SANDBOX / DEMO" : "OAuth 2.0"}) with zero banking credentials stored.`
        );
      } else {
        await onSuccess(`Authorization cancelled for ${institution.official_name}.`);
      }
    } catch (err: any) {
      setError(err.message || "Authorization callback failed.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#0d1322] border border-[#263457] rounded-2xl p-6 space-y-4 shadow-2xl">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-3">
            <InstitutionLogo
              code={institution.legacy_code}
              logoSource={institution.logo_source}
              logoVerified={institution.logo_verified}
              name={institution.official_name}
            />
            <div>
              <h3 className="text-sm font-bold text-white">{institution.official_name}</h3>
              <span className="inline-flex items-center gap-1 text-[10.5px] font-semibold text-purple-300">
                <Lock className="w-3 h-3" />
                <span>{institution.provider.provider_name} · SANDBOX / DEMO</span>
              </span>
            </div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close authorization dialog" className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        {/* Strict Zero-Credential Banner */}
        <div className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-[11px] text-amber-200 flex items-start gap-2">
          <ShieldAlert className="w-4 h-4 text-amber-400 shrink-0 mt-0.5" />
          <span>
            <strong>Zero-Credential Policy:</strong> Never enter your banking password, MFS PIN, card CVV, or OTP here. Only an encrypted OAuth token reference is issued.
          </span>
        </div>

        {error && (
          <div className="p-2.5 rounded-lg bg-red-500/10 border border-red-500/30 text-xs text-red-300">
            {error}
          </div>
        )}

        {step === "prepare" ? (
          <form onSubmit={handleInitiate} className="space-y-3.5 text-xs">
            <div>
              <label className="block text-slate-300 font-medium mb-1">Account Type</label>
              <select
                value={accountType}
                onChange={(e) => setAccountType(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white"
              >
                {institution.account_types.map((t) => (
                  <option key={t} value={t}>
                    {t}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label className="block text-slate-300 font-medium mb-1">
                Masked Account Reference / Alias (Last 4 digits only, optional)
              </label>
              <input
                type="text"
                maxLength={16}
                value={accountAlias}
                onChange={(e) => setAccountAlias(e.target.value)}
                placeholder="e.g. 4821 (optional sandbox ref)"
                className="w-full px-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white font-mono"
              />
            </div>

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={onClose}
                className="px-4 py-2 rounded-lg bg-[#141c30] text-slate-300"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={busy}
                className="px-4 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold"
              >
                {busy ? "Preparing OAuth..." : "Continue to Consent"}
              </button>
            </div>
          </form>
        ) : (
          challenge && (
            <div className="space-y-3.5 text-xs">
              <div className="p-3 rounded-xl bg-[#080c17] border border-[#1c2640] space-y-1.5">
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Consent State</span>
                  <span className="font-mono text-emerald-300">{challenge.masked_account_reference}</span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Mode</span>
                  <span className="px-2 py-0.5 rounded bg-purple-500/20 text-purple-200 font-semibold text-[10.5px]">
                    {challenge.is_sandbox ? "OFFICIAL SANDBOX / DEMO" : "PRODUCTION OAUTH 2.0"}
                  </span>
                </div>
                <a
                  href={challenge.official_authorization_url}
                  target="_blank"
                  rel="noopener noreferrer"
                  className="inline-flex items-center gap-1 text-sky-400 hover:underline pt-1"
                >
                  <span>Inspect Official Institution Auth / API Docs</span>
                  <ExternalLink className="w-3 h-3" />
                </a>
              </div>

              <div className="space-y-1.5">
                <div className="font-semibold text-slate-200">Grant Read-Only Permissions:</div>
                {(institution.provider.supported_scopes || ["Transaction History", "Account Statements"]).map(
                  (scope) => {
                    const checked = selectedScopes.includes(scope);
                    return (
                      <label
                        key={scope}
                        className="flex items-center justify-between p-2 rounded-lg bg-[#080d1a] border border-[#1a243d] cursor-pointer"
                      >
                        <span className="text-slate-200">{scope}</span>
                        <input
                          type="checkbox"
                          checked={checked}
                          onChange={() => toggleScope(scope)}
                          className="accent-purple-500 w-4 h-4"
                        />
                      </label>
                    );
                  }
                )}
              </div>

              <div className="flex justify-end gap-2 pt-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleDecision("reject")}
                  className="px-3.5 py-2 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/30 text-red-300 font-semibold"
                >
                  Reject
                </button>
                <button
                  type="button"
                  disabled={busy}
                  onClick={() => handleDecision("approve")}
                  className="px-4 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold inline-flex items-center gap-1.5"
                >
                  <CheckCircle2 className="w-4 h-4" />
                  <span>{busy ? "Authorizing..." : "Approve Authorization"}</span>
                </button>
              </div>
            </div>
          )
        )}
      </div>
    </div>
  );
};

/* ============================================================================
   3. CONNECTED ACCOUNT VIEW & PERMISSIONS MODAL
   ============================================================================ */
export const ConnectedAccountManageModal: React.FC<{
  account: ConnectedAccount;
  initialTab?: "view" | "permissions";
  onClose: () => void;
  onUpdated: (msg: string) => Promise<void>;
}> = ({ account, initialTab = "view", onClose, onUpdated }) => {
  const availableScopes = [
    "Transaction History",
    "Account Statements",
    "Balance Metadata",
    "Fraud Risk Telemetry",
  ];
  const [scopes, setScopes] = useState<string[]>(account.granted_permissions);
  const [busy, setBusy] = useState(false);

  const toggle = (s: string) => {
    setScopes((prev) => (prev.includes(s) ? prev.filter((x) => x !== s) : [...prev, s]));
  };

  const handleSavePermissions = async () => {
    if (scopes.length === 0) return;
    setBusy(true);
    try {
      await api.request(`/api/v1/connectors/accounts/${account.id}/permissions`, {
        method: "PATCH",
        body: JSON.stringify({ granted_permissions: scopes }),
      });
      onClose();
      await onUpdated(`Updated access scopes for ${account.institution_name}.`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#0d1322] border border-[#263457] rounded-2xl p-6 space-y-4 shadow-2xl">
        <div className="flex items-start justify-between gap-2">
          <div className="flex items-center gap-3">
            <InstitutionLogo
              logoSource={account.logo_source}
              logoVerified={account.logo_verified}
              name={account.institution_name}
            />
            <div>
              <h3 className="text-sm font-bold text-white">{account.institution_name}</h3>
              <div className="text-[11px] text-slate-400">
                {account.country_flag} {account.country_name} · {account.account_type}
              </div>
            </div>
          </div>
          <button type="button" onClick={onClose} aria-label="Close account manager" className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="grid grid-cols-2 gap-2 text-xs bg-[#080c17] p-3 rounded-xl border border-[#1a243d]">
          <div>
            <span className="text-slate-400 block">Masked Account</span>
            <span className="font-mono text-white font-semibold">{account.masked_account_reference}</span>
          </div>
          <div>
            <span className="text-slate-400 block">Status</span>
            <span className="text-emerald-300 font-semibold">
              {account.authorization_status} {account.is_sandbox ? "(SANDBOX)" : ""}
            </span>
          </div>
          <div className="col-span-2">
            <span className="text-slate-400 block">Last Successful Sync</span>
            <span className="text-slate-200">
              {account.last_sync_at ? formatLocalDateTime(account.last_sync_at) : "Never"}
            </span>
          </div>
        </div>

        <div className="space-y-2 text-xs">
          <div className="font-semibold text-slate-200">
            {initialTab === "permissions" ? "Manage Granted Permissions:" : "Authorized Data Scopes:"}
          </div>
          {availableScopes.map((scope) => (
            <label
              key={scope}
              className="flex items-center justify-between p-2.5 rounded-lg bg-[#080d1a] border border-[#1a243d] cursor-pointer"
            >
              <span className="text-slate-200">{scope}</span>
              <input
                type="checkbox"
                checked={scopes.includes(scope)}
                onChange={() => toggle(scope)}
                className="accent-purple-500 w-4 h-4"
              />
            </label>
          ))}
        </div>

        <div className="flex justify-end gap-2 pt-2">
          <button type="button" onClick={onClose} className="px-3.5 py-2 rounded-lg bg-[#141c30] text-xs text-slate-300">
            Close
          </button>
          <button
            type="button"
            disabled={busy || scopes.length === 0}
            onClick={handleSavePermissions}
            className="px-4 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-xs font-semibold text-white"
          >
            {busy ? "Saving..." : "Save Permissions"}
          </button>
        </div>
      </div>
    </div>
  );
};

/* ============================================================================
   4. STATEMENT UPLOAD MODAL
   ============================================================================ */
export const StatementUploadModal: React.FC<{
  institutionName: string;
  onClose: () => void;
  onUploaded: (msg: string) => Promise<void>;
}> = ({ institutionName, onClose, onUploaded }) => {
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) return;
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("institution", institutionName);
      fd.append("file", uploadFile);
      const res = await api.request<{ imported_count: number; skipped_duplicates: number }>(
        "/api/v1/transactions/upload-statement",
        { method: "POST", body: fd }
      );
      onClose();
      await onUploaded(
        `Statement processed for ${institutionName}: ${res.imported_count} new transaction(s) imported, ${res.skipped_duplicates} duplicate(s) skipped.`
      );
    } catch (err: any) {
      onClose();
      await onUploaded(`Upload failed: ${err.message}`);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4">
      <div className="w-full max-w-md bg-[#0d1322] border border-[#243252] rounded-2xl p-6 space-y-4 shadow-2xl">
        <div className="flex items-center justify-between">
          <h3 className="text-base font-bold text-white">Upload Statement ({institutionName})</h3>
          <button type="button" onClick={onClose} aria-label="Close statement upload modal" className="text-slate-400 hover:text-white">
            <X className="w-4 h-4" />
          </button>
        </div>
        <p className="text-xs text-slate-400">
          Upload `.csv`, `.pdf`, `.xlsx`, `.jsonl`, `.xml`, `.yaml`, `.html`, `.md`, `.avro`, `.pb`, or receipt image (`.png`, `.jpg`, `.webp`) — max 5 MB.
        </p>
        <form onSubmit={handleSubmit} className="space-y-4">
          <input
            type="file"
            accept=".csv,.pdf,.xlsx,.jsonl,.xml,.yaml,.yml,.html,.htm,.md,.avro,.pb,.png,.jpg,.jpeg,.webp"
            required
            onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
            className="w-full text-xs text-slate-300 file:mr-3 file:py-2 file:px-3 file:rounded-lg file:border-0 file:bg-[#2e2259] file:text-white"
          />
          <div className="flex justify-end gap-2">
            <button type="button" onClick={onClose} className="px-4 py-2 rounded-lg bg-[#141c30] text-xs text-slate-300">
              Cancel
            </button>
            <button
              type="submit"
              disabled={busy || !uploadFile}
              className="px-4 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-xs font-semibold text-white"
            >
              {busy ? "Processing..." : "Import & Analyze"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
