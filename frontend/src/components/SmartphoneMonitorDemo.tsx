import React, { useEffect, useState } from "react";
import {
  Activity,
  AlertOctagon,
  ArrowUpRight,
  BatteryCharging,
  BellRing,
  CheckCircle2,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Wifi,
} from "lucide-react";

export type DemoPhase =
  | "alert_visible"
  | "alert_exit"
  | "tx_visible"
  | "tx_exit"
  | "idle_gap";

export interface SimulatedTransaction {
  id: string;
  amount: string;
  type: string;
  recipient: string;
  time: string;
  status: string;
  alertScore: number;
}

const SIMULATED_TRANSACTIONS: SimulatedTransaction[] = [
  {
    id: "FS-TRX-20481",
    amount: "৳45,000.00",
    type: "Money Transfer",
    recipient: "Demo Account",
    time: "10:45 AM",
    status: "Processing",
    alertScore: 92,
  },
  {
    id: "FS-TRX-20489",
    amount: "৳12,500.00",
    type: "bKash Transfer",
    recipient: "Demo Wallet #02",
    time: "10:46 AM",
    status: "Processing",
    alertScore: 92,
  },
  {
    id: "FS-TRX-20494",
    amount: "৳8,750.00",
    type: "Nagad Payment",
    recipient: "Demo Merchant",
    time: "10:48 AM",
    status: "Processing",
    alertScore: 92,
  },
  {
    id: "FS-TRX-20503",
    amount: "৳32,000.00",
    type: "Bank Transfer",
    recipient: "Demo Account #04",
    time: "10:51 AM",
    status: "Processing",
    alertScore: 92,
  },
  {
    id: "FS-TRX-20517",
    amount: "৳67,500.00",
    type: "Money Transfer",
    recipient: "Demo Vault #05",
    time: "10:54 AM",
    status: "Processing",
    alertScore: 92,
  },
];

// Exact sequential timings (ms)
const TIMINGS: Record<DemoPhase, number> = {
  alert_visible: 3000, // Stage 1: Critical Fraud Alert visible for 3s
  alert_exit: 400,     // Stage 2: Alert disappears smoothly in 0.4s
  tx_visible: 4000,    // Stage 3: Transaction Notification visible for 4s
  tx_exit: 400,        // Stage 4: Notification disappears upward in 0.4s
  idle_gap: 1000,      // Stage 5: Normal monitoring view for 1s before next cycle
};

interface SmartphoneMonitorDemoProps {
  onStageUpdate?: (info: {
    phase: DemoPhase;
    tx: SimulatedTransaction;
    cycleIndex: number;
  }) => void;
}

export const SmartphoneMonitorDemo: React.FC<SmartphoneMonitorDemoProps> = ({
  onStageUpdate,
}) => {
  const [phase, setPhase] = useState<DemoPhase>("alert_visible");
  const [cycleIndex, setCycleIndex] = useState<number>(0);

  const currentTx = SIMULATED_TRANSACTIONS[cycleIndex % SIMULATED_TRANSACTIONS.length];

  // Deterministic non-overlapping sequential state machine
  useEffect(() => {
    const duration = TIMINGS[phase];
    const timer = window.setTimeout(() => {
      if (phase === "alert_visible") {
        setPhase("alert_exit");
      } else if (phase === "alert_exit") {
        setPhase("tx_visible");
      } else if (phase === "tx_visible") {
        setPhase("tx_exit");
      } else if (phase === "tx_exit") {
        setPhase("idle_gap");
      } else {
        setCycleIndex((prev) => (prev + 1) % SIMULATED_TRANSACTIONS.length);
        setPhase("alert_visible");
      }
    }, duration);

    return () => window.clearTimeout(timer);
  }, [phase]);

  useEffect(() => {
    onStageUpdate?.({ phase, tx: currentTx, cycleIndex });
  }, [phase, currentTx, cycleIndex, onStageUpdate]);

  const showAlert = phase === "alert_visible" || phase === "alert_exit";
  const showTxNotification = phase === "tx_visible" || phase === "tx_exit";

  return (
    <div
      className="fs-keep-dark relative mx-auto select-none flex flex-col items-center"
      aria-label="Simulated FinSphere AI smartphone fraud alert and transaction notification monitor"
    >
      {/* Ambient backdrop glow matching active stage */}
      <div
        className={`pointer-events-none absolute -inset-4 rounded-[56px] blur-2xl transition-colors duration-500 ${
          showAlert
            ? "bg-red-600/20"
            : showTxNotification
            ? "bg-indigo-600/25"
            : "bg-purple-700/15"
        }`}
      />

      {/* Realistic Titanium Smartphone Chassis */}
      <div className="relative w-[304px] sm:w-[330px] h-[612px] sm:h-[636px] rounded-[44px] p-[11px] bg-gradient-to-b from-[#2b354f] via-[#151c2e] to-[#0a0f1c] shadow-[0_28px_70px_rgba(0,0,0,0.75)] border border-slate-600/40">
        {/* Hardware Side Buttons */}
        <div className="hidden sm:block absolute -left-[3px] top-28 w-[3px] h-8 rounded-l bg-slate-600/70" />
        <div className="hidden sm:block absolute -left-[3px] top-40 w-[3px] h-12 rounded-l bg-slate-600/70" />
        <div className="hidden sm:block absolute -left-[3px] top-56 w-[3px] h-12 rounded-l bg-slate-600/70" />
        <div className="hidden sm:block absolute -right-[3px] top-36 w-[3px] h-16 rounded-r bg-slate-600/70" />

        {/* Inner Dark Phone Screen */}
        <div className="relative w-full h-full rounded-[34px] bg-[#060913] border border-[#1a233a] overflow-hidden flex flex-col">
          {/* Mobile OS Status Bar + Dynamic Island */}
          <div className="relative z-30 px-5 pt-3 pb-2 flex items-center justify-between text-[11px] font-semibold text-slate-200 bg-[#060913]/90 backdrop-blur-sm shrink-0">
            <span className="font-mono tracking-tight">{currentTx.time.replace(/ (AM|PM)/, "")}</span>

            {/* Dynamic Island */}
            <div className="w-24 h-[22px] rounded-full bg-black border border-slate-800/80 flex items-center justify-between px-2.5 shadow-inner">
              <span
                className={`w-2 h-2 rounded-full transition-colors duration-300 ${
                  showAlert
                    ? "bg-red-500 animate-ping"
                    : showTxNotification
                    ? "bg-indigo-400 animate-pulse"
                    : "bg-emerald-400"
                }`}
              />
              <span className="w-2.5 h-2.5 rounded-full bg-[#11192b] border border-slate-700/60" />
            </div>

            <div className="flex items-center gap-1.5 text-slate-300">
              <Wifi className="w-3 h-3" />
              <BatteryCharging className="w-3.5 h-3.5 text-emerald-400" />
            </div>
          </div>

          {/* Mobile Screen Viewport */}
          <div className="relative flex-1 overflow-hidden flex flex-col justify-between px-3.5 pt-2 pb-3">
            {/* =============================================================== */}
            {/* NORMAL TRANSACTION MONITORING INTERFACE (Always in background)  */}
            {/* =============================================================== */}
            <div className="space-y-3 flex-1 flex flex-col">
              {/* App Header */}
              <div className="flex items-center justify-between bg-[#0c1222] border border-[#1d2842] rounded-2xl px-3 py-2.5">
                <div className="flex items-center gap-2">
                  <div className="w-7 h-7 rounded-lg bg-[#271d4d] border border-purple-500/40 flex items-center justify-center">
                    <ShieldCheck className="w-4 h-4 text-purple-300" />
                  </div>
                  <div>
                    <div className="text-xs font-bold text-white leading-none">FinSphere AI</div>
                    <div className="text-[9px] font-semibold uppercase tracking-wider text-purple-300 mt-0.5">
                      Mobile Shield
                    </div>
                  </div>
                </div>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-500/10 border border-emerald-500/30 text-[9px] font-bold text-emerald-300 uppercase">
                  <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                  <span>Live</span>
                </span>
              </div>

              {/* Shield Telemetry Summary */}
              <div className="rounded-2xl bg-gradient-to-br from-[#0e1528] via-[#0b1020] to-[#11132b] border border-[#1f2c4a] p-3.5 space-y-2.5">
                <div className="flex items-center justify-between">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Monitoring Status
                  </span>
                  <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-indigo-500/15 border border-indigo-400/30 text-indigo-300">
                    Simulated Demo
                  </span>
                </div>

                <div className="flex items-center justify-between">
                  <div>
                    <div className="text-sm font-bold text-white">Real-Time Guard Active</div>
                    <div className="text-[11px] text-slate-400 mt-0.5">
                      Behavioral • Rule • Graph Engine
                    </div>
                  </div>
                  <div className="w-10 h-10 rounded-xl bg-emerald-500/10 border border-emerald-500/30 flex items-center justify-center shrink-0">
                    <Activity className="w-5 h-5 text-emerald-400" />
                  </div>
                </div>

                <div className="grid grid-cols-3 gap-1.5 pt-1 text-center">
                  <div className="rounded-lg bg-[#080c17] border border-[#1a2338] py-1.5 px-1">
                    <div className="text-[9px] text-slate-400">Device</div>
                    <div className="text-[10px] font-bold text-emerald-400">Verified</div>
                  </div>
                  <div className="rounded-lg bg-[#080c17] border border-[#1a2338] py-1.5 px-1">
                    <div className="text-[9px] text-slate-400">Risk Floor</div>
                    <div className="text-[10px] font-bold text-indigo-300">0–100 AI</div>
                  </div>
                  <div className="rounded-lg bg-[#080c17] border border-[#1a2338] py-1.5 px-1">
                    <div className="text-[9px] text-slate-400">Protection</div>
                    <div className="text-[10px] font-bold text-purple-300">3-Tier</div>
                  </div>
                </div>
              </div>

              {/* Normal Transaction Stream Placeholder */}
              <div className="rounded-2xl bg-[#0b101e] border border-[#19233b] p-3 flex-1 flex flex-col justify-between">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-400">
                    Demo Activity Feed
                  </span>
                  <span className="text-[9px] text-slate-500 font-mono">Cycle #{cycleIndex + 1}</span>
                </div>

                <div className="space-y-2 flex-1">
                  <div className="flex items-center justify-between p-2 rounded-xl bg-[#070b14] border border-[#151e33]">
                    <div className="flex items-center gap-2">
                      <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400 shrink-0" />
                      <div>
                        <div className="text-[11px] font-semibold text-slate-200">Session Baseline</div>
                        <div className="text-[9px] text-slate-500">IP &amp; Device Fingerprint OK</div>
                      </div>
                    </div>
                    <span className="text-[10px] font-mono text-emerald-400">Safe</span>
                  </div>

                  <div className="flex items-center justify-between p-2 rounded-xl bg-[#070b14] border border-[#151e33]">
                    <div className="flex items-center gap-2">
                      <Smartphone className="w-3.5 h-3.5 text-indigo-400 shrink-0" />
                      <div>
                        <div className="text-[11px] font-semibold text-slate-200">Account Watch</div>
                        <div className="text-[9px] text-slate-500">bKash • Nagad • Bank Sync</div>
                      </div>
                    </div>
                    <span className="text-[10px] font-mono text-indigo-300">Active</span>
                  </div>

                  <div className="flex items-center justify-between p-2 rounded-xl bg-[#070b14] border border-[#151e33]">
                    <div className="flex items-center gap-2">
                      <ArrowUpRight className="w-3.5 h-3.5 text-purple-400 shrink-0" />
                      <div>
                        <div className="text-[11px] font-semibold text-slate-200">Next Event Ready</div>
                        <div className="text-[9px] text-slate-500">Sequential Stream Active</div>
                      </div>
                    </div>
                    <span className="text-[10px] font-mono text-slate-400">Demo</span>
                  </div>
                </div>

                <div className="mt-2 pt-2 border-t border-[#151e33] text-center text-[9px] text-slate-500">
                  Simulated demo stream • Not real customer data
                </div>
              </div>
            </div>

            {/* =============================================================== */}
            {/* STAGE 1 & 2: CRITICAL FRAUD ALERT OVERLAY (ONLY WHEN ALERT)     */}
            {/* Completely removed before Transaction Notification renders      */}
            {/* =============================================================== */}
            {showAlert && (
              <div
                key={`alert-${cycleIndex}`}
                className={`absolute inset-x-3 top-2 bottom-3 z-20 flex flex-col justify-center ${
                  phase === "alert_exit" ? "animate-fs-alert-out" : "animate-fs-alert-in"
                }`}
              >
                <div className="relative rounded-3xl bg-gradient-to-b from-[#230910] via-[#16070c] to-[#0f0609] border-2 border-red-500/80 p-4 flex flex-col justify-between h-full animate-fs-red-glow">
                  {/* Top Badge */}
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-red-500/20 border border-red-400/50 text-[10px] font-extrabold uppercase tracking-widest text-red-200">
                      <span className="w-1.5 h-1.5 rounded-full bg-red-400 animate-ping" />
                      <span>SIMULATED ALERT</span>
                    </span>
                    <span className="text-[10px] font-mono font-bold text-red-300/90">
                      {currentTx.time}
                    </span>
                  </div>

                  {/* Animated Warning Core */}
                  <div className="text-center space-y-2.5 my-auto py-2">
                    <div className="relative w-16 h-16 mx-auto flex items-center justify-center">
                      <div className="absolute inset-0 rounded-full bg-red-500/25 blur-md animate-pulse" />
                      <div className="relative w-14 h-14 rounded-2xl bg-red-500/20 border border-red-400/70 flex items-center justify-center shadow-[0_0_24px_rgba(239,68,68,0.55)]">
                        <ShieldAlert className="w-8 h-8 text-red-400 animate-pulse" />
                      </div>
                    </div>

                    <div className="text-xs font-black tracking-[0.2em] uppercase text-red-400">
                      🚨 FRAUD ALERT
                    </div>

                    <h3 className="text-xl font-extrabold text-white leading-tight">
                      Critical Risk Detected!
                    </h3>

                    {/* Score Pill */}
                    <div className="mx-auto max-w-[210px] rounded-2xl bg-black/50 border border-red-500/45 px-3.5 py-2.5 space-y-1.5">
                      <div className="flex items-center justify-between text-xs">
                        <span className="text-slate-300 font-medium">Risk Score:</span>
                        <span className="font-mono text-base font-black text-red-400">
                          {currentTx.alertScore}%
                        </span>
                      </div>
                      <div className="w-full h-1.5 rounded-full bg-red-950 overflow-hidden">
                        <div
                          className="h-full rounded-full bg-gradient-to-r from-orange-500 via-red-500 to-rose-400"
                          style={{ width: `${currentTx.alertScore}%` }}
                        />
                      </div>
                    </div>

                    <p className="text-xs text-red-100/90 leading-snug px-1">
                      Suspicious transaction activity detected.
                    </p>
                  </div>

                  {/* Bottom Status Strip */}
                  <div className="space-y-2 pt-2 border-t border-red-500/25">
                    <div className="flex items-center justify-between rounded-xl bg-red-500/15 border border-red-500/40 px-3 py-2 text-xs">
                      <span className="flex items-center gap-1.5 font-semibold text-red-200">
                        <AlertOctagon className="w-3.5 h-3.5 text-red-400" />
                        <span>Status:</span>
                      </span>
                      <span className="font-extrabold uppercase tracking-wider text-red-300">
                        Critical
                      </span>
                    </div>
                    <div className="text-center text-[9.5px] text-red-300/75 font-medium">
                      Simulated security demonstration • Auto-clearing
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* =============================================================== */}
            {/* STAGE 3 & 4: TRANSACTION NOTIFICATION (ONLY AFTER ALERT GONE)   */}
            {/* Slides down cleanly from top and slides back up on exit         */}
            {/* =============================================================== */}
            {showTxNotification && (
              <div
                key={`tx-${cycleIndex}`}
                className={`absolute inset-x-3 top-2 z-20 ${
                  phase === "tx_exit" ? "animate-fs-notif-out" : "animate-fs-notif-in"
                }`}
              >
                <div className="rounded-2xl bg-gradient-to-b from-[#131b36] via-[#0d1428] to-[#090e1d] border border-indigo-400/55 p-3.5 shadow-[0_14px_38px_rgba(79,70,229,0.42)] space-y-3">
                  {/* Notification Header */}
                  <div className="flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <div className="w-7 h-7 rounded-lg bg-gradient-to-br from-indigo-500 to-purple-600 flex items-center justify-center shrink-0 shadow-[0_0_14px_rgba(99,102,241,0.5)]">
                        <BellRing className="w-3.5 h-3.5 text-white" />
                      </div>
                      <div className="text-[11px] font-bold text-white leading-tight">
                        FinSphere AI – Transaction Notification
                      </div>
                    </div>
                    <span className="px-1.5 py-0.5 rounded bg-indigo-500/20 border border-indigo-400/35 text-[8.5px] font-bold uppercase tracking-wider text-indigo-200 shrink-0">
                      Simulated
                    </span>
                  </div>

                  {/* Prominent Transaction Amount */}
                  <div className="rounded-xl bg-[#070b17] border border-indigo-500/35 px-3 py-2.5 text-center shadow-inner">
                    <div className="text-2xl font-black tracking-tight text-transparent bg-clip-text bg-gradient-to-r from-white via-indigo-100 to-cyan-200 font-mono">
                      {currentTx.amount}
                    </div>
                    <div className="text-[11px] font-semibold text-indigo-300 mt-0.5">
                      Transaction Detected
                    </div>
                  </div>

                  {/* Readable Transaction Details */}
                  <div className="space-y-1.5 text-[11px] bg-[#080d1b]/90 rounded-xl border border-[#1b2745] p-2.5">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-slate-400">Transaction ID:</span>
                      <span className="font-mono font-bold text-slate-100">{currentTx.id}</span>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-slate-400">Transaction Type:</span>
                      <span className="font-semibold text-slate-200">{currentTx.type}</span>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-slate-400">Recipient:</span>
                      <span className="font-semibold text-slate-200">{currentTx.recipient}</span>
                    </div>
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-slate-400">Time:</span>
                      <span className="font-mono text-slate-200">{currentTx.time}</span>
                    </div>
                    <div className="flex items-center justify-between gap-2 pt-1 border-t border-[#18223d]">
                      <span className="text-slate-400">Status:</span>
                      <span className="inline-flex items-center gap-1.5 font-bold text-indigo-300">
                        <span className="w-1.5 h-1.5 rounded-full bg-indigo-400 animate-ping" />
                        <span>{currentTx.status}</span>
                      </span>
                    </div>
                  </div>

                  <div className="text-center text-[9px] text-slate-400">
                    Simulated demonstration transaction • Cycle {cycleIndex + 1} of{" "}
                    {SIMULATED_TRANSACTIONS.length}
                  </div>
                </div>
              </div>
            )}

            {/* Home Indicator Bar */}
            <div className="relative z-30 pt-2 flex justify-center shrink-0">
              <div className="w-28 h-1 rounded-full bg-slate-600/75" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
