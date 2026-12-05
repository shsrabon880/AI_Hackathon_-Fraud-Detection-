import { api } from "./api";

export interface IncidentReportSummary {
  id: number;
  report_id: string;
  incident_ref: string;
  transaction_id?: number | null;
  alert_id?: number | null;
  recipient_ref?: string | null;
  report_version: string;
  risk_score: number;
  risk_classification: string;
  incident_status: string;
  report_status: string;
  pdf_sha256: string;
  pdf_byte_size: number;
  created_at: string;
  last_downloaded_at?: string | null;
  download_url: string;
}

export async function generateAndDownloadIncidentPdf(params: {
  transactionId?: number;
  txRef?: string;
  alertId?: number;
  recipientQuery?: string;
}): Promise<IncidentReportSummary> {
  try {
    const res = await api.request<{
      message: string;
      report: IncidentReportSummary;
    }>("/api/v1/reports/generate", {
      method: "POST",
      body: JSON.stringify({
        transaction_id: params.transactionId ?? null,
        tx_ref: params.txRef ?? null,
        alert_id: params.alertId ?? null,
        recipient_query: params.recipientQuery ?? null,
      }),
    });

    await api.downloadFile(
      `/api/v1/reports/${encodeURIComponent(res.report.report_id)}/download`,
      `FraudShield_Report_${res.report.report_id}.pdf`
    );
    return res.report;
  } catch (err: any) {
    const rawMsg = err?.message || "Failed to generate Fraud Incident PDF.";
    try {
      const parsed = JSON.parse(rawMsg);
      if (parsed?.message && Array.isArray(parsed?.missing_fields)) {
        throw new Error(`${parsed.message} Missing: ${parsed.missing_fields.join(", ")}`);
      }
    } catch {
      // plain string message
    }
    throw new Error(rawMsg);
  }
}

export async function downloadExistingIncidentPdf(reportId: string): Promise<void> {
  await api.downloadFile(
    `/api/v1/reports/${encodeURIComponent(reportId)}/download`,
    `FraudShield_Report_${reportId}.pdf`
  );
}
