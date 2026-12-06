import React, { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import {
  BellRing,
  CheckCircle2,
  Clock,
  Download,
  ShieldAlert,
  ShieldCheck,
  X,
  XCircle,
} from "lucide-react";
import { api, API_BASE } from "../services/api";
import { generateAndDownloadIncidentPdf } from "../services/reportDownloader";
import { startFraudAlarm, stopFraudAlarm, unlockAudio } from "../utils/alarmAudio";
import { parseServerDate } from "../utils/dateTime";
import { classifyRiskCategory, isCriticalRisk } from "../utils/riskClassification";

export interface EvaluatedTxResult {
  id: number;
  tx_ref: string;
  amount: number;
  currency: string;
  tx_type: string;
  recipient_name: string;
  recipient_account_masked: string;
  source_institution: string;
  dest_institution: string;
  status: string;
  device_label: string;
  ip_address: string;
  location_label: string;
  latitude: number | null;
  longitude: number | null;
  risk_score: number;
  risk_level: string;
  risk_category?: string;
  tier: "NORMAL_REVIEW" | "CRITICAL_AUTO_REJECT" | string;
  tier_number: 1 | 2 | number;
  auto_reject_deadline?: string | null;
  auto_rejected_at?: string | null;
  evaluation_ms?: number;
  forensics?: {
    device_model: string;
    os: string;
    browser: string;
    sim_operator: string;
    phone_masked: string;
    battery_pct: string;
  };
  assessment?: {
    overall_score: number;
    ml_score: number;
    graph_score: number;
    rule_score: number;
    recommended_action: string;
    agent_rationale: string;
    feature_explanations: {
      feature: string;
      label: string;
      raw_value: string;
      contribution_points: number;
      severity: string;
      explanation: string;
    }[];
  };
}

export interface AccountNotification {
  id: number;
  user_id?: number;
  transaction_id?: number | null;
  tx_ref?: string | null;
  event_type?: string;
  category: string;
  severity: string;
  title: string;
  message: string;
  risk_score?: number | null;
  risk_category?: string | null;
  transaction_amount?: number | null;
  currency?: string;
  transaction_status?: string | null;
  is_read: boolean;
  created_at: string;
}

interface TopPopupItem {
  key: string;
  notifId?: number;
  transactionId?: number | null;
  txRef: string;
  amount: number;
  currency: string;
  riskScore: number;
  riskCategory: "Normal / Review Risk" | "Critical Risk";
  status: string;
  title: string;
  subtitle: string;
  eventType: string;
  isCritical: boolean;
  deadlineMs?: number | null;
}

interface LookupRiskAlertInput {
  risk_score: number;
  recipient_name: string;
  recipient_account_masked: string;
  dest_institution: string;
  source_institution?: string;
  location_label?: string;
  ip_address?: string;
  amount?: number;
}

interface RiskDecisionContextValue {
  submitAndRouteTransaction: (payload: Record<string, any>) => Promise<EvaluatedTxResult>;
  triggerLookupRiskAlert: (info: LookupRiskAlertInput) => Promise<void>;
  runQuickTest: (preset: "normal" | "critical" | "low" | "medium" | "high") => Promise<void>;
  triggerAlarmTest: () => Promise<void>;
  lastUpdateTick: number;
  notifications: AccountNotification[];
  unreadCount: number;
  refreshNotifications: () => Promise<void>;
  markNotificationRead: (id: number) => Promise<void>;
  markAllNotificationsRead: () => Promise<void>;
}

const RiskDecisionContext = createContext<RiskDecisionContextValue | null>(null);

function formatMoney(amount: number, currency = "BDT"): string {
  const symbol = currency === "BDT" ? "৳" : `${currency} `;
  return `${symbol}${Number(amount || 0).toLocaleString(undefined, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  })}`;
}

export const RiskDecisionProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [notifications, setNotifications] = useState<AccountNotification[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [popupQueue, setPopupQueue] = useState<TopPopupItem[]>([]);
  const [countdownLeft, setCountdownLeft] = useState<number>(5);
  const [busyDecision, setBusyDecision] = useState(false);
  const [lastUpdateTick, setLastUpdateTick] = useState(0);

  const seenNotifIdsRef = useRef<Set<number>>(new Set());
  const seenEventKeysRef = useRef<Set<string>>(new Set());
  const initializedRef = useRef(false);

  const activePopup = popupQueue[0] || null;

  const enqueuePopup = useCallback((item: TopPopupItem) => {
    if (seenEventKeysRef.current.has(item.key)) return;
    seenEventKeysRef.current.add(item.key);
    setPopupQueue((prev) => {
      if (prev.some((p) => p.key === item.key)) return prev;
      // Critical alerts jump immediately after current critical or prepend ahead of queued info popups
      if (item.isCritical && prev.length > 0 && !prev[0].isCritical) {
        return [item, ...prev];
      }
      return [...prev, item];
    });
  }, []);

  const dismissPopup = useCallback((key: string) => {
    stopFraudAlarm();
    setPopupQueue((prev) => prev.filter((p) => p.key !== key));
  }, []);

  const ingestNotificationBatch = useCallback(
    (items: AccountNotification[], unread: number) => {
      setNotifications(items);
      setUnreadCount(unread);

      if (!initializedRef.current) {
        initializedRef.current = true;
        const nowMs = Date.now();
        items.forEach((n) => {
          seenNotifIdsRef.current.add(n.id);
          // Also ignore old history on initial mount; surface only brand-new (< 8s) unread events
          const createdMs = parseServerDate(n.created_at)?.getTime() ?? Number.NaN;
          if (!n.is_read && !Number.isNaN(createdMs) && nowMs - createdMs <= 8000 && n.tx_ref) {
            const score = Number(n.risk_score ?? 0);
            const crit = isCriticalRisk(score);
            enqueuePopup({
              key: `notif:${n.id}:${n.event_type || "ev"}`,
              notifId: n.id,
              transactionId: n.transaction_id,
              txRef: n.tx_ref,
              amount: Number(n.transaction_amount ?? 0),
              currency: n.currency || "BDT",
              riskScore: score,
              riskCategory: classifyRiskCategory(score),
              status: n.transaction_status || "Updated",
              title: n.title,
              subtitle: n.message,
              eventType: n.event_type || "tx_status_changed",
              isCritical: crit && n.event_type === "critical_alert",
            });
          }
        });
        return;
      }

      const newlyArrived = items
        .filter((n) => !seenNotifIdsRef.current.has(n.id))
        .sort((a, b) => a.id - b.id);

      newlyArrived.forEach((n) => {
        seenNotifIdsRef.current.add(n.id);
        const score = Number(n.risk_score ?? 0);
        const crit = isCriticalRisk(score);

        // If backend reports final tx_rejected, sync & advance any waiting critical alert popup
        if (n.event_type === "tx_rejected" && n.tx_ref) {
          stopFraudAlarm();
          setLastUpdateTick((t) => t + 1);
          setPopupQueue((prev) => prev.filter((p) => !(p.txRef === n.tx_ref && p.eventType === "critical_alert")));
        }

        if (n.event_type === "tx_approved") {
          setLastUpdateTick((t) => t + 1);
        }

        if (n.tx_ref || n.event_type !== "system") {
          const isPendingCritical = crit && n.event_type === "critical_alert";
          const evKey = n.tx_ref
            ? `tx:${n.tx_ref}:${n.event_type || n.id}`
            : `notif:${n.id}`;
          enqueuePopup({
            key: evKey,
            notifId: n.id,
            transactionId: n.transaction_id,
            txRef: n.tx_ref || `NOTIF-${n.id}`,
            amount: Number(n.transaction_amount ?? 0),
            currency: n.currency || "BDT",
            riskScore: score,
            riskCategory: classifyRiskCategory(score),
            status: n.transaction_status || (n.event_type === "tx_rejected" ? "Auto-Rejected" : "Processing"),
            title: isPendingCritical
              ? "🚨 FraudShield Critical Alert"
              : n.event_type === "tx_rejected"
              ? "🚨 Transaction Rejected"
              : "FinSphere AI – Transaction Update",
            subtitle: isPendingCritical
              ? "Suspicious Transaction Detected!"
              : n.event_type === "tx_rejected"
              ? "Critical-risk transaction automatically rejected."
              : n.event_type === "tx_approved"
              ? "Transaction Approved"
              : "Transaction Detected",
            eventType: n.event_type || "tx_status_changed",
            isCritical: isPendingCritical || n.event_type === "tx_rejected",
            deadlineMs: isPendingCritical ? Date.now() + 5000 : null,
          });
        }
      });
    },
    [enqueuePopup]
  );

  const refreshNotifications = useCallback(async () => {
    try {
      const res = await api.request<{ unread_count: number; items: AccountNotification[] }>(
        "/api/v1/notifications"
      );
      ingestNotificationBatch(res.items || [], res.unread_count || 0);
    } catch {
      // Ignore transient network errors when offline
    }
  }, [ingestNotificationBatch]);

  const markNotificationRead = useCallback(
    async (id: number) => {
      await api.request(`/api/v1/notifications/${id}/read`, { method: "PATCH" });
      await refreshNotifications();
    },
    [refreshNotifications]
  );

  const markAllNotificationsRead = useCallback(async () => {
    await api.request("/api/v1/notifications/read-all", { method: "POST" });
    await refreshNotifications();
  }, [refreshNotifications]);

  // Real-time authenticated SSE connection + secure polling fallback
  useEffect(() => {
    let active = true;
    let abortCtrl = new AbortController();

    refreshNotifications();

    const startSseLoop = async () => {
      while (active) {
        try {
          abortCtrl = new AbortController();
          const token = api.getToken();
          const headers: Record<string, string> = {};
          if (token) {
            headers["Authorization"] = `Bearer ${token}`;
          }
          const resp = await fetch(`${API_BASE}/api/v1/notifications/stream`, {
            method: "GET",
            headers,
            credentials: "include",
            signal: abortCtrl.signal,
          });
          if (!resp.ok || !resp.body) {
            throw new Error("SSE stream unavailable");
          }
          const reader = resp.body.getReader();
          const decoder = new TextDecoder();
          let buffer = "";
          while (active) {
            const { value, done } = await reader.read();
            if (done) break;
            buffer += decoder.decode(value, { stream: true });
            const chunks = buffer.split("\n\n");
            buffer = chunks.pop() || "";
            for (const chunk of chunks) {
              const line = chunk.trim();
              if (!line.startsWith("data:")) continue;
              try {
                const payload = JSON.parse(line.slice(5).trim());
                if (Array.isArray(payload.latest)) {
                  setNotifications((prev) => {
                    const merged = [...payload.latest];
                    const seen = new Set(merged.map((m: AccountNotification) => m.id));
                    prev.forEach((old) => {
                      if (!seen.has(old.id)) merged.push(old);
                    });
                    ingestNotificationBatch(merged.slice(0, 50), payload.unread_count || 0);
                    return merged.slice(0, 50);
                  });
                }
              } catch {
                // Ignore malformed SSE chunk
              }
            }
          }
        } catch {
          // Fallback pause before reconnect
          await new Promise((r) => window.setTimeout(r, 4000));
        }
      }
    };

    startSseLoop();
    const pollTimer = window.setInterval(refreshNotifications, 4000);

    return () => {
      active = false;
      abortCtrl.abort();
      window.clearInterval(pollTimer);
    };
  }, [ingestNotificationBatch, refreshNotifications]);

  // Active top popup lifecycle:
  // - Normal / Review (0–79%) stays ~5 seconds and auto-dismisses cleanly
  // - Critical pending alert runs exact 5-second countdown synced with server deadline, then triggers backend check
  useEffect(() => {
    if (!activePopup) return;

    if (activePopup.eventType === "critical_alert") {
      const targetMs = activePopup.deadlineMs || Date.now() + 5000;
      const updateTimer = () => {
        const remSec = Math.max(0, Math.ceil((targetMs - Date.now()) / 1000));
        setCountdownLeft(remSec);
        if (remSec <= 0) {
          stopFraudAlarm();
          // Fetch backend state immediately after deadline expires so server-enforced rejection arrives cleanly
          refreshNotifications();
          if (activePopup.transactionId && activePopup.transactionId > 0) {
            api
              .request<EvaluatedTxResult>(`/api/v1/transactions/${activePopup.transactionId}`)
              .then((tx) => {
                setLastUpdateTick((t) => t + 1);
                if (tx.status === "Auto-Rejected") {
                  setPopupQueue((prev) =>
                    prev.filter((p) => p.key !== activePopup.key)
                  );
                }
              })
              .catch(() => null);
          } else {
            dismissPopup(activePopup.key);
          }
        }
      };
      updateTimer();
      const iv = window.setInterval(updateTimer, 250);
      return () => window.clearInterval(iv);
    }

    // Normal transaction update / Final rejection result -> visible for 5 seconds
    const t = window.setTimeout(() => {
      dismissPopup(activePopup.key);
    }, 5000);
    return () => window.clearTimeout(t);
  }, [activePopup, dismissPopup, refreshNotifications]);

  const routeEvaluatedTx = useCallback(
    async (res: EvaluatedTxResult) => {
      setLastUpdateTick((t) => t + 1);
      const critical = isCriticalRisk(res.risk_score);
      const parsedDeadline = parseServerDate(res.auto_reject_deadline)?.getTime();
      const deadlineMs = parsedDeadline ?? Date.now() + 5000;

      if (critical) {
        enqueuePopup({
          key: `tx:${res.tx_ref}:critical_alert`,
          transactionId: res.id,
          txRef: res.tx_ref,
          amount: res.amount,
          currency: res.currency || "BDT",
          riskScore: res.risk_score,
          riskCategory: "Critical Risk",
          status: "Automatic Rejection Initiated",
          title: "🚨 FraudShield Critical Alert",
          subtitle: "Suspicious Transaction Detected!",
          eventType: "critical_alert",
          isCritical: true,
          deadlineMs: Number.isNaN(deadlineMs) ? Date.now() + 5000 : deadlineMs,
        });
        await startFraudAlarm();
      } else {
        enqueuePopup({
          key: `tx:${res.tx_ref}:tx_processing`,
          transactionId: res.id,
          txRef: res.tx_ref,
          amount: res.amount,
          currency: res.currency || "BDT",
          riskScore: res.risk_score,
          riskCategory: "Normal / Review Risk",
          status: res.status || "Processing",
          title: "FinSphere AI – Transaction Update",
          subtitle: "Transaction Detected",
          eventType: "tx_processing",
          isCritical: false,
        });
      }
      // Also pull notifications so dedupe keys & NotificationCenter stay aligned
      await refreshNotifications();
    },
    [enqueuePopup, refreshNotifications]
  );

  const handlePopupAction = async (action: "APPROVE" | "NOT_APPROVE") => {
    if (!activePopup) return;
    if (activePopup.isCritical && action === "APPROVE") return;
    setBusyDecision(true);
    stopFraudAlarm();
    try {
      if (activePopup.transactionId && activePopup.transactionId > 0) {
        await api.request(`/api/v1/transactions/${activePopup.transactionId}/tier-decision`, {
          method: "POST",
          body: JSON.stringify({ action }),
        });
      }
      dismissPopup(activePopup.key);
      setLastUpdateTick((t) => t + 1);
      await refreshNotifications();
    } finally {
      setBusyDecision(false);
    }
  };

  const triggerLookupRiskAlert = async (info: LookupRiskAlertInput) => {
    await unlockAudio();
    const score = info.risk_score;
    const critical = isCriticalRisk(score);
    const category = classifyRiskCategory(score);

    const synthetic: EvaluatedTxResult = {
      id: 0,
      tx_ref: `LK-${Date.now().toString(36).toUpperCase()}`,
      amount: info.amount ?? 15000,
      currency: "BDT",
      tx_type: "Recipient Pre-Transfer Check",
      recipient_name: info.recipient_name,
      recipient_account_masked: info.recipient_account_masked,
      source_institution: info.source_institution || "FraudShield Account",
      dest_institution: info.dest_institution,
      status: critical ? "Pending Auto-Rejection" : "Processing",
      device_label: navigator.platform || "Web Client",
      ip_address: info.ip_address || "103.148.72.14",
      location_label: info.location_label || "Dhaka, Bangladesh",
      latitude: null,
      longitude: null,
      risk_score: score,
      risk_level: category,
      risk_category: category,
      tier: critical ? "CRITICAL_AUTO_REJECT" : "NORMAL_REVIEW",
      tier_number: critical ? 2 : 1,
      evaluation_ms: 14,
    };
    await routeEvaluatedTx(synthetic);
  };

  const submitAndRouteTransaction = async (payload: Record<string, any>) => {
    await unlockAudio();
    const res = await api.request<EvaluatedTxResult>("/api/v1/transactions", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    await routeEvaluatedTx(res);
    return res;
  };

  const runQuickTest = async (preset: "normal" | "critical" | "low" | "medium" | "high") => {
    await unlockAudio();
    const isCrit = preset === "critical" || preset === "high";
    const payload = isCrit
      ? {
          amount: 45000,
          tx_type: "Cash Out",
          recipient_name: "Unverified Offshore Wallet",
          recipient_account: "01999884433",
          source_institution: "BRAC Bank",
          dest_institution: "Unknown External Gateway",
          ip_address: "103.21.244.0",
          location_label: "Moscow, Russia",
          simulated_risk_score: 92,
        }
      : {
          amount: 12500,
          tx_type: "Transfer",
          recipient_name: "Demo Account",
          recipient_account: "01855992211",
          source_institution: "City Bank",
          dest_institution: "BRAC Bank",
          ip_address: "103.148.72.14",
          location_label: "Dhaka, Bangladesh",
          simulated_risk_score: 45,
        };
    await submitAndRouteTransaction(payload);
  };

  const triggerAlarmTest = async () => {
    await startFraudAlarm();
    window.setTimeout(() => stopFraudAlarm(), 1400);
  };

  return (
    <RiskDecisionContext.Provider
      value={{
        submitAndRouteTransaction,
        triggerLookupRiskAlert,
        runQuickTest,
        triggerAlarmTest,
        lastUpdateTick,
        notifications,
        unreadCount,
        refreshNotifications,
        markNotificationRead,
        markAllNotificationsRead,
      }}
    >
      {children}

      {/* ================================================================== */}
      {/* TOP-CENTER REAL-TIME ACCOUNT TRANSACTION NOTIFICATION POPUP QUEUE  */}
      {/* Never overlaps; displays one queued notification at a time          */}
      {/* ================================================================== */}
      {activePopup && (
        <div
          key={activePopup.key}
          role="status"
          aria-live={activePopup.isCritical ? "assertive" : "polite"}
          className="fs-toast-wrapper fixed top-14 inset-x-0 z-50 flex justify-center px-3 pointer-events-none"
        >
          <div
            className={`pointer-events-auto w-full max-w-[404px] animate-fs-notif-in rounded-2xl p-4 backdrop-blur-xl border shadow-2xl space-y-3 ${
              activePopup.isCritical
                ? "bg-[#19070d]/95 border-red-500/80 shadow-[0_18px_50px_rgba(239,68,68,0.48)]"
                : "bg-[#0c1326]/95 border-indigo-400/55 shadow-[0_18px_46px_rgba(79,70,229,0.38)]"
            }`}
          >
            {/* Header Row */}
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <div
                  className={`w-9 h-9 rounded-xl flex items-center justify-center shrink-0 border ${
                    activePopup.isCritical
                      ? "bg-red-500/20 border-red-400/60 text-red-400 animate-pulse"
                      : "bg-indigo-500/20 border-indigo-400/50 text-indigo-300"
                  }`}
                >
                  {activePopup.isCritical ? (
                    <ShieldAlert className="w-5 h-5" />
                  ) : (
                    <BellRing className="w-5 h-5" />
                  )}
                </div>
                <div>
                  <div
                    className={`text-xs font-extrabold tracking-wide ${
                      activePopup.isCritical ? "text-red-300" : "text-white"
                    }`}
                  >
                    {activePopup.title}
                  </div>
                  <div className="text-[11px] text-slate-300">{activePopup.subtitle}</div>
                </div>
              </div>

              <div className="flex items-center gap-1.5">
                {popupQueue.length > 1 && (
                  <span className="px-2 py-0.5 rounded-full bg-slate-800 border border-slate-700 text-[10px] font-mono text-slate-300">
                    +{popupQueue.length - 1} queued
                  </span>
                )}
                {activePopup.eventType !== "critical_alert" && (
                  <button
                    type="button"
                    onClick={() => dismissPopup(activePopup.key)}
                    aria-label="Close notification"
                    className="p-1 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 transition-colors"
                  >
                    <X className="w-4 h-4" />
                  </button>
                )}
              </div>
            </div>

            {/* Transaction Amount & Risk Details Grid */}
            <div
              className={`rounded-xl p-3 border space-y-1.5 text-xs ${
                activePopup.isCritical
                  ? "bg-black/45 border-red-500/35"
                  : "bg-[#070b17]/90 border-[#1b2745]"
              }`}
            >
              <div className="flex items-center justify-between gap-2 pb-1.5 border-b border-white/10">
                <span className="text-slate-400">Amount:</span>
                <span className="text-base font-extrabold font-mono text-white">
                  {formatMoney(activePopup.amount, activePopup.currency)}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Transaction ID:</span>
                <span className="font-mono font-semibold text-blue-300">{activePopup.txRef}</span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Risk Score:</span>
                <span
                  className={`font-mono font-bold ${
                    activePopup.isCritical ? "text-red-400" : "text-indigo-300"
                  }`}
                >
                  {Math.round(activePopup.riskScore)}%
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Risk Category:</span>
                <span
                  className={`font-semibold ${
                    activePopup.isCritical ? "text-red-300" : "text-indigo-200"
                  }`}
                >
                  {activePopup.riskCategory}
                </span>
              </div>
              <div className="flex items-center justify-between gap-2">
                <span className="text-slate-400">Status:</span>
                <span
                  className={`font-bold ${
                    activePopup.isCritical ? "text-red-400" : "text-emerald-300"
                  }`}
                >
                  {activePopup.status}
                </span>
              </div>
            </div>

            {/* Footer Actions / 5s Countdown for Critical Risk */}
            {activePopup.eventType === "critical_alert" ? (
              <div className="space-y-2">
                <div className="flex items-center justify-between text-[11px] font-semibold text-red-200">
                  <span className="flex items-center gap-1.5">
                    <Clock className="w-3.5 h-3.5 text-red-400 animate-spin" />
                    <span>Automatic rejection in</span>
                  </span>
                  <span className="font-mono text-sm font-black text-red-400">
                    {countdownLeft}s
                  </span>
                </div>
                <div className="w-full h-1.5 rounded-full bg-red-950 overflow-hidden">
                  <div
                    className="h-full bg-gradient-to-r from-orange-500 to-red-500 transition-all duration-200"
                    style={{ width: `${Math.min(100, (countdownLeft / 5) * 100)}%` }}
                  />
                </div>
                <div className="flex items-center justify-end gap-2 pt-1">
                  <button
                    type="button"
                    disabled={busyDecision}
                    onClick={() => handlePopupAction("NOT_APPROVE")}
                    className="px-3.5 py-1.5 rounded-lg bg-red-600 hover:bg-red-500 text-white text-xs font-bold flex items-center gap-1.5 transition-colors"
                  >
                    <XCircle className="w-3.5 h-3.5" />
                    <span>Reject Now</span>
                  </button>
                </div>
              </div>
            ) : (
              activePopup.eventType === "tx_processing" &&
              activePopup.transactionId &&
              activePopup.transactionId > 0 && (
                <div className="flex items-center justify-end gap-2 pt-0.5">
                  <button
                    type="button"
                    disabled={busyDecision}
                    onClick={() => handlePopupAction("NOT_APPROVE")}
                    className="px-2.5 py-1 rounded-lg bg-[#151d36] hover:bg-red-500/20 border border-slate-600/50 hover:border-red-500/40 text-[11px] font-semibold text-slate-200 transition-colors"
                  >
                    Reject
                  </button>
                  <button
                    type="button"
                    disabled={busyDecision}
                    onClick={() => handlePopupAction("APPROVE")}
                    className="px-3 py-1 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-[11px] font-bold flex items-center gap-1 transition-colors"
                  >
                    <CheckCircle2 className="w-3.5 h-3.5" />
                    <span>Confirm</span>
                  </button>
                </div>
              )
            )}

            {activePopup.eventType === "tx_rejected" && (
              <div className="flex items-center justify-between gap-2 text-[11px] text-red-200 pt-0.5">
                <span className="flex items-center gap-1.5">
                  <ShieldCheck className="w-3.5 h-3.5 text-red-400" />
                  <span>Auto-rejected on backend.</span>
                </span>
                {(activePopup.transactionId || activePopup.txRef) && (
                  <button
                    type="button"
                    onClick={() =>
                      generateAndDownloadIncidentPdf({
                        transactionId: activePopup.transactionId ?? undefined,
                        txRef: activePopup.txRef,
                      }).catch(() => null)
                    }
                    className="px-2.5 py-1 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-white font-semibold inline-flex items-center gap-1"
                  >
                    <Download className="w-3 h-3" />
                    <span>Incident PDF</span>
                  </button>
                )}
              </div>
            )}
          </div>
        </div>
      )}
    </RiskDecisionContext.Provider>
  );
};

export function useRiskDecision() {
  const ctx = useContext(RiskDecisionContext);
  if (!ctx) throw new Error("useRiskDecision must be used within RiskDecisionProvider");
  return ctx;
}
