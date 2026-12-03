import React, { useState } from "react";
import { Bell, CheckCheck, ShieldAlert, X } from "lucide-react";
import { useDeviceMode } from "../context/DeviceModeContext";
import { useLanguage } from "../context/LanguageContext";
import { useRiskDecision } from "../context/RiskDecisionContext";

export const NotificationCenter: React.FC = () => {
  const { isPhoneMode } = useDeviceMode();
  const { t, formatDate } = useLanguage();
  const {
    notifications,
    unreadCount,
    refreshNotifications,
    markNotificationRead,
    markAllNotificationsRead,
  } = useRiskDecision();
  const [open, setOpen] = useState(false);

  return (
    <div className="relative">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) refreshNotifications();
        }}
        aria-label={t("notifications")}
        className="relative p-2 rounded-lg bg-[#0d1322] border border-[#1d2842] text-slate-300 hover:text-white hover:border-purple-500/50 transition-colors"
      >
        <Bell className="w-4 h-4" />
        {unreadCount > 0 && (
          <span className="absolute -top-1 -right-1 min-w-[18px] h-[18px] px-1 rounded-full bg-red-500 text-white text-[10px] font-bold flex items-center justify-center">
            {unreadCount > 9 ? "9+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div
          className={`fixed z-50 max-h-[75vh] bg-[#0d1322] border border-[#243252] rounded-xl shadow-2xl flex flex-col overflow-hidden ${
            isPhoneMode
              ? "top-[88px] left-1/2 -translate-x-1/2 w-[min(398px,calc(100vw-1.5rem))]"
              : "sm:absolute right-3 sm:right-0 top-14 sm:top-11 w-[92vw] sm:w-96"
          }`}
        >
          <div className="px-4 py-3 border-b border-[#1d2842] flex items-center justify-between">
            <span className="text-xs font-bold uppercase tracking-wider text-white">
              {t("notifications")} ({unreadCount})
            </span>
            <div className="flex items-center gap-2">
              {unreadCount > 0 && (
                <button
                  type="button"
                  onClick={markAllNotificationsRead}
                  className="text-[11px] text-purple-300 hover:text-white flex items-center gap-1"
                >
                  <CheckCheck className="w-3.5 h-3.5" />
                  <span>{t("mark_all_read")}</span>
                </button>
              )}
              <button
                type="button"
                onClick={() => setOpen(false)}
                className="text-slate-400 hover:text-white"
              >
                <X className="w-4 h-4" />
              </button>
            </div>
          </div>

          <div className="overflow-y-auto divide-y divide-[#182238] flex-1">
            {notifications.length === 0 ? (
              <div className="p-6 text-center text-xs text-slate-400">{t("no_notifications")}</div>
            ) : (
              notifications.map((n) => (
                <div
                  key={n.id}
                  onClick={() => !n.is_read && markNotificationRead(n.id)}
                  className={`p-3.5 text-xs space-y-1.5 cursor-pointer transition-colors ${
                    n.is_read ? "bg-[#0d1322] opacity-75" : "bg-[#121930] hover:bg-[#16203d]"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-semibold text-white flex items-center gap-1.5">
                      <ShieldAlert
                        className={`w-3.5 h-3.5 shrink-0 ${
                          n.severity === "critical"
                            ? "text-red-400"
                            : n.severity === "high" || n.severity === "warning"
                            ? "text-orange-400"
                            : "text-blue-400"
                        }`}
                      />
                      <span>{n.title}</span>
                    </span>
                    {!n.is_read && <span className="w-2 h-2 rounded-full bg-purple-400 shrink-0" />}
                  </div>

                  {n.tx_ref && (
                    <div className="flex flex-wrap items-center gap-1.5 text-[10.5px] pt-0.5">
                      <span className="px-1.5 py-0.5 rounded bg-[#080d1a] border border-[#1d2842] font-mono text-blue-300">
                        {n.tx_ref}
                      </span>
                      {typeof n.transaction_amount === "number" && (
                        <span className="px-1.5 py-0.5 rounded bg-[#080d1a] border border-[#1d2842] font-mono font-bold text-white">
                          {n.currency === "BDT" ? "৳" : `${n.currency || "BDT"} `}
                          {n.transaction_amount.toLocaleString()}
                        </span>
                      )}
                      {typeof n.risk_score === "number" && (
                        <span
                          className={`px-1.5 py-0.5 rounded font-semibold border ${
                            n.risk_score >= 80
                              ? "bg-red-500/15 text-red-300 border-red-500/35"
                              : "bg-indigo-500/15 text-indigo-300 border-indigo-400/35"
                          }`}
                        >
                          {Math.round(n.risk_score)}% · {n.risk_category || "Normal / Review Risk"}
                        </span>
                      )}
                      {n.transaction_status && (
                        <span className="px-1.5 py-0.5 rounded bg-slate-800/80 text-slate-200 font-medium">
                          {n.transaction_status}
                        </span>
                      )}
                    </div>
                  )}

                  <p className="text-slate-300 leading-relaxed">{n.message}</p>
                  <div className="flex items-center justify-between text-[10px] text-slate-500">
                    <span>{formatDate(n.created_at)}</span>
                    {!n.is_read && <span className="text-purple-400 font-medium">Mark as read</span>}
                  </div>
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
};
