import React, { useCallback, useEffect, useState } from "react";
import {
  CheckCircle2,
  Download,
  Eye,
  FileText,
  Loader2,
  Plus,
  Search,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { api } from "../services/api";
import {
  downloadExistingIncidentPdf,
  generateAndDownloadIncidentPdf,
  IncidentReportSummary,
} from "../services/reportDownloader";
import { formatLocalDateTime } from "../utils/dateTime";

interface ReportDetail extends IncidentReportSummary {
  manifest?: {
    report_id?: string;
    report_version?: string;
    manifest_sha256?: string;
    evidence_count?: number;
    evidence_records?: {
      evidence_id: string;
      evidence_type: string;
      original_ref: string;
      collected_at: string;
      source: string;
      integrity: string;
    }[];
  };
  audit_trail?: {
    id: number;
    action: string;
    actor_email: string;
    ip_address: string;
    status: string;
    created_at: string;
  }[];
}

interface VerificationResult {
  report_id: string;
  integrity_verified: boolean;
  stored_sha256: string;
  computed_sha256: string | null;
  disclaimer: string;
}

export const IncidentReportsPage: React.FC = () => {
  const [reports, setReports] = useState<IncidentReportSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [riskFilter, setRiskFilter] = useState("all");
  const [statusFilter, setStatusFilter] = useState("all");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");

  const [quickRef, setQuickRef] = useState("");
  const [generating, setGenerating] = useState(false);
  const [downloadingId, setDownloadingId] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [inspectDetail, setInspectDetail] = useState<ReportDetail | null>(null);
  const [verifyState, setVerifyState] = useState<VerificationResult | null>(null);
  const [verifying, setVerifying] = useState(false);

  const loadReports = useCallback(async () => {
    setLoading(true);
    try {
      const qs = new URLSearchParams();
      if (search.trim()) qs.set("search", search.trim());
      if (riskFilter !== "all") qs.set("risk_classification", riskFilter);
      if (statusFilter !== "all") qs.set("incident_status", statusFilter);
      if (dateFrom) qs.set("date_from", dateFrom);
      if (dateTo) qs.set("date_to", dateTo);
      const res = await api.request<{ items: IncidentReportSummary[] }>(
        `/api/v1/reports?${qs.toString()}`
      );
      setReports(res.items || []);
    } catch (err: any) {
      setError(err.message || "Failed to load Fraud Incident Reports.");
    } finally {
      setLoading(false);
    }
  }, [search, riskFilter, statusFilter, dateFrom, dateTo]);

  useEffect(() => {
    loadReports();
  }, [loadReports]);

  const handleQuickGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    const cleaned = quickRef.trim();
    if (!cleaned) {
      setError("Enter a valid Transaction Reference (e.g. TX-...) or Alert ID.");
      return;
    }
    setError(null);
    setNotice(null);
    setGenerating(true);
    try {
      const isAlertRef = cleaned.toUpperCase().startsWith("ALERT-") && /^\d+$/.test(cleaned.slice(6));
      const report = await generateAndDownloadIncidentPdf(
        isAlertRef
          ? { alertId: parseInt(cleaned.slice(6), 10) }
          : { txRef: cleaned }
      );
      setQuickRef("");
      setNotice(
        `Generated & downloaded ${report.report_id} (SHA-256: ${report.pdf_sha256.slice(0, 16)}...).`
      );
      await loadReports();
    } catch (err: any) {
      setError(err.message || "Unable to generate incident report.");
    } finally {
      setGenerating(false);
    }
  };

  const handleDownload = async (reportId: string) => {
    setError(null);
    setDownloadingId(reportId);
    try {
      await downloadExistingIncidentPdf(reportId);
      setNotice(`Downloaded PDF report ${reportId}.`);
      await loadReports();
    } catch (err: any) {
      setError(err.message || "Failed to download PDF report.");
    } finally {
      setDownloadingId(null);
    }
  };

  const handleInspect = async (reportId: string, resetVerify = true) => {
    setError(null);
    if (resetVerify) {
      setVerifyState(null);
    }
    try {
      const detail = await api.request<ReportDetail>(`/api/v1/reports/${encodeURIComponent(reportId)}`);
      setInspectDetail(detail);
    } catch (err: any) {
      setError(err.message || "Failed to load report details.");
    }
  };

  const handleVerifyIntegrity = async (reportId: string) => {
    setVerifying(true);
    try {
      const res = await api.request<VerificationResult>(
        `/api/v1/reports/${encodeURIComponent(reportId)}/verify`
      );
      setVerifyState(res);
      await handleInspect(reportId, false);
    } catch (err: any) {
      setError(err.message || "Integrity verification failed.");
    } finally {
      setVerifying(false);
    }
  };

  return (
    <div className="space-y-5">
      {/* Header */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-2.5">
            <FileText className="w-6 h-6 text-[#a78bfa]" />
            <span>Fraud Incident Reports</span>
          </h1>
          <p className="text-xs text-slate-400 mt-1">
            Generate, verify SHA-256 integrity, and download multi-page PDF evidence summaries backed by database records.
          </p>
        </div>

        <form onSubmit={handleQuickGenerate} className="flex flex-wrap items-center gap-2">
          <input
            type="text"
            value={quickRef}
            onChange={(e) => setQuickRef(e.target.value)}
            placeholder="Transaction Ref (TX-...) or ALERT-1"
            className="w-56 sm:w-64 px-3 py-2 rounded-xl bg-[#0d1322] border border-[#1d2842] text-xs text-white font-mono focus:outline-none focus:border-purple-500"
          />
          <button
            type="submit"
            disabled={generating}
            className="px-3.5 py-2 rounded-xl bg-[#4c3599] hover:bg-[#5e42bd] text-white text-xs font-semibold inline-flex items-center gap-1.5 disabled:opacity-50"
          >
            {generating ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Plus className="w-3.5 h-3.5" />}
            <span>Generate PDF</span>
          </button>
        </form>
      </div>

      {notice && (
        <div className="p-3 rounded-xl bg-emerald-500/10 border border-emerald-500/30 text-xs text-emerald-300 flex items-center justify-between gap-2">
          <span>{notice}</span>
          <button type="button" onClick={() => setNotice(null)}>
            <X className="w-4 h-4" />
          </button>
        </div>
      )}
      {error && (
        <div className="p-3 rounded-xl bg-red-500/10 border border-red-500/30 text-xs text-red-300 flex items-center justify-between gap-2">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)}>
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Search & Filters */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-3 text-xs">
        <div className="relative lg:col-span-2">
          <Search className="w-4 h-4 text-slate-500 absolute start-3 top-2.5" />
          <input
            type="text"
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            placeholder="Search Report ID, Incident Ref, Status..."
            className="w-full ps-9 pe-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-white focus:outline-none focus:border-purple-500"
          />
        </div>

        <select
          value={riskFilter}
          onChange={(e) => setRiskFilter(e.target.value)}
          aria-label="Filter by risk classification"
          className="px-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-slate-200"
        >
          <option value="all">All Risk Tiers</option>
          <option value="Normal / Review Risk">Normal / Review Risk (0–79%)</option>
          <option value="Critical Risk">Critical Risk (80–100%)</option>
        </select>

        <select
          value={statusFilter}
          onChange={(e) => setStatusFilter(e.target.value)}
          aria-label="Filter by incident status"
          className="px-3 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-slate-200"
        >
          <option value="all">All Incident Statuses</option>
          <option value="Auto-Rejected">Auto-Rejected</option>
          <option value="Pending Auto-Rejection">Pending Auto-Rejection</option>
          <option value="Flagged">Flagged</option>
          <option value="Completed">Completed</option>
          <option value="Approved by User">Approved by User</option>
          <option value="Rejected by User">Rejected by User</option>
        </select>

        <div className="lg:col-span-2 grid grid-cols-2 gap-1.5 min-w-0">
          <input
            type="date"
            value={dateFrom}
            onChange={(e) => setDateFrom(e.target.value)}
            aria-label="From date"
            className="w-full min-w-0 px-2 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-slate-200"
          />
          <input
            type="date"
            value={dateTo}
            onChange={(e) => setDateTo(e.target.value)}
            aria-label="To date"
            className="w-full min-w-0 px-2 py-2 rounded-lg bg-[#080d1a] border border-[#1d2842] text-slate-200"
          />
        </div>
      </div>

      {/* Reports Table */}
      <div className="bg-[#0d1322] border border-[#1d2842] rounded-xl overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-[#080c17] border-b border-[#1d2842] text-slate-400">
              <tr>
                <th className="px-4 py-3">Report ID</th>
                <th className="px-4 py-3">Incident ID</th>
                <th className="px-4 py-3">Generated (UTC)</th>
                <th className="px-4 py-3">Risk Classification</th>
                <th className="px-4 py-3">Incident Status</th>
                <th className="px-4 py-3">Report Status / SHA-256</th>
                <th className="px-4 py-3 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-[#161f33]">
              {loading ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                    Loading Fraud Incident Reports...
                  </td>
                </tr>
              ) : reports.length === 0 ? (
                <tr>
                  <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                    No Fraud Incident Reports generated yet. Click{" "}
                    <strong>Download Fraud Incident Report (PDF)</strong> from Transactions, Alerts,
                    Investigation, or Recipient Lookup to generate an evidence report.
                  </td>
                </tr>
              ) : (
                reports.map((r) => {
                  const isCrit = r.risk_score >= 80;
                  return (
                    <tr key={r.report_id} className="hover:bg-[#131b30] transition-colors">
                      <td className="px-4 py-3 font-mono font-semibold text-purple-300">
                        {r.report_id}
                      </td>
                      <td className="px-4 py-3 font-mono text-blue-400">{r.incident_ref}</td>
                      <td className="px-4 py-3 text-slate-300">
                        {formatLocalDateTime(r.created_at, undefined, true)}
                      </td>
                      <td className="px-4 py-3">
                        <span
                          className={`px-2 py-0.5 rounded text-[11px] font-semibold border ${
                            isCrit
                              ? "bg-red-500/15 border-red-500/35 text-red-400"
                              : "bg-indigo-500/15 border-indigo-500/35 text-indigo-300"
                          }`}
                        >
                          {Math.round(r.risk_score)}% · {r.risk_classification}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-slate-200">{r.incident_status}</td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1.5">
                          <span className="px-2 py-0.5 rounded bg-emerald-500/15 text-emerald-300 text-[10.5px] font-semibold">
                            {r.report_status}
                          </span>
                          <span className="font-mono text-[10.5px] text-slate-400" title={r.pdf_sha256}>
                            {r.pdf_sha256.slice(0, 12)}...
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center justify-end gap-1.5">
                          <button
                            type="button"
                            onClick={() => handleInspect(r.report_id)}
                            className="px-2.5 py-1.5 rounded-lg bg-[#141c30] hover:bg-[#1d2945] border border-[#243252] text-slate-200 inline-flex items-center gap-1"
                          >
                            <Eye className="w-3.5 h-3.5 text-sky-400" />
                            <span>Inspect</span>
                          </button>
                          <button
                            type="button"
                            disabled={downloadingId === r.report_id}
                            onClick={() => handleDownload(r.report_id)}
                            data-testid={`download-report-${r.report_id}`}
                            className="px-3 py-1.5 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold inline-flex items-center gap-1.5 disabled:opacity-50"
                          >
                            {downloadingId === r.report_id ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <Download className="w-3.5 h-3.5" />
                            )}
                            <span>Download PDF</span>
                          </button>
                        </div>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Integrity & Evidence Manifest Modal */}
      {inspectDetail && (
        <div
          className="fixed inset-0 z-50 bg-black/75 backdrop-blur-sm flex items-center justify-center p-4"
          role="dialog"
          aria-modal="true"
        >
          <div className="w-full max-w-3xl bg-[#0d1322] border border-[#243252] rounded-2xl p-5 sm:p-6 space-y-4 max-h-[88vh] overflow-y-auto shadow-2xl text-xs">
            <div className="flex items-start justify-between gap-3 border-b border-[#1d2842] pb-3">
              <div>
                <div className="font-mono text-purple-300 font-bold">{inspectDetail.report_id}</div>
                <h2 className="text-base font-bold text-white">
                  Evidence Manifest &amp; Integrity Audit — {inspectDetail.incident_ref}
                </h2>
              </div>
              <button
                type="button"
                onClick={() => setInspectDetail(null)}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 bg-[#080c17] p-3.5 rounded-xl border border-[#1a243d]">
              <div>
                <span className="text-slate-400 block text-[10.5px]">Stored PDF SHA-256</span>
                <span className="font-mono text-[11px] text-emerald-300 break-all">
                  {inspectDetail.pdf_sha256}
                </span>
              </div>
              <div>
                <span className="text-slate-400 block text-[10.5px]">Manifest SHA-256</span>
                <span className="font-mono text-[11px] text-sky-300 break-all">
                  {inspectDetail.manifest?.manifest_sha256 || "Not Available"}
                </span>
              </div>
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2">
              <button
                type="button"
                disabled={verifying}
                onClick={() => handleVerifyIntegrity(inspectDetail.report_id)}
                className="px-3.5 py-2 rounded-lg bg-emerald-500/15 hover:bg-emerald-500/25 border border-emerald-500/35 text-emerald-300 font-semibold inline-flex items-center gap-1.5"
              >
                {verifying ? (
                  <Loader2 className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <ShieldCheck className="w-3.5 h-3.5" />
                )}
                <span>Verify SHA-256 Integrity</span>
              </button>

              <button
                type="button"
                onClick={() => handleDownload(inspectDetail.report_id)}
                className="px-3.5 py-2 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold inline-flex items-center gap-1.5"
              >
                <Download className="w-3.5 h-3.5" />
                <span>Download Fraud Incident Report (PDF)</span>
              </button>
            </div>

            {verifyState && (
              <div
                className={`p-3 rounded-xl border flex items-start gap-2 ${
                  verifyState.integrity_verified
                    ? "bg-emerald-500/10 border-emerald-500/35 text-emerald-300"
                    : "bg-red-500/10 border-red-500/35 text-red-300"
                }`}
              >
                {verifyState.integrity_verified ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0 mt-0.5" />
                ) : (
                  <ShieldAlert className="w-4 h-4 shrink-0 mt-0.5" />
                )}
                <div className="space-y-1">
                  <div className="font-bold">
                    {verifyState.integrity_verified
                      ? "Integrity Verified: Recomputed SHA-256 matches stored record."
                      : "Integrity Mismatch Detected!"}
                  </div>
                  <div className="text-[11px] opacity-90">{verifyState.disclaimer}</div>
                </div>
              </div>
            )}

            {/* Evidence Manifest Records */}
            <div className="space-y-2">
              <div className="font-bold text-white uppercase tracking-wider text-[11px]">
                Preserved Evidence Records ({inspectDetail.manifest?.evidence_records?.length || 0})
              </div>
              <div className="space-y-1.5 max-h-48 overflow-y-auto">
                {(inspectDetail.manifest?.evidence_records || []).map((ev) => (
                  <div
                    key={ev.evidence_id}
                    className="p-2.5 rounded-lg bg-[#080c17] border border-[#1a243d] flex flex-wrap items-center justify-between gap-2"
                  >
                    <div>
                      <span className="font-mono text-purple-300 font-semibold">{ev.evidence_id}</span>{" "}
                      <span className="text-white font-medium">· {ev.evidence_type}</span>
                      <div className="text-[11px] text-slate-400">
                        Ref: {ev.original_ref} · Source: {ev.source}
                      </div>
                    </div>
                    <div className="text-right text-[10.5px] text-slate-400">
                      <div>{ev.collected_at}</div>
                      <div className="text-emerald-300 font-medium">{ev.integrity}</div>
                    </div>
                  </div>
                ))}
              </div>
            </div>

            {/* Audit Trail */}
            {inspectDetail.audit_trail && inspectDetail.audit_trail.length > 0 && (
              <div className="space-y-2">
                <div className="font-bold text-white uppercase tracking-wider text-[11px]">
                  Report Audit Trail
                </div>
                <div className="space-y-1 max-h-36 overflow-y-auto">
                  {inspectDetail.audit_trail.map((a) => (
                    <div
                      key={a.id}
                      className="px-3 py-2 rounded-lg bg-[#080c17] border border-[#1a243d] flex items-center justify-between gap-2 text-[11px]"
                    >
                      <span className="font-mono text-sky-300">{a.action}</span>
                      <span className="text-slate-400">{a.actor_email}</span>
                      <span className="text-slate-400">{formatLocalDateTime(a.created_at, undefined, true)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
