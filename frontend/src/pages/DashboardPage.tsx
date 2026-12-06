import React, { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  Crosshair,
  Download,
  Globe,
  Info,
  MailWarning,
  Network,
  Search,
  Server,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
  Volume2,
  Wifi,
  Zap,
} from "lucide-react";
import { GoogleGeoMap } from "../components/GoogleGeoMap";
import { RiskGauge } from "../components/RiskGauge";
import { UserAvatar } from "../components/UserAvatar";
import { useAuth } from "../context/AuthContext";
import { useRiskDecision } from "../context/RiskDecisionContext";
import { formatLocalTime, formatTimeInZone } from "../utils/dateTime";
import { api } from "../services/api";
import { isCriticalRisk } from "../utils/riskClassification";

interface DashboardOverview {
  intel: {
    ip_address: string;
    risk_score: number;
    risk_level: string;
    is_demo_data: boolean;
    risk_summary: { key: string; label: string; value: string; status: "danger" | "warning" | "safe" }[];
    geo_location: {
      country: string;
      country_code: string;
      region: string;
      city: string;
      latitude: number;
      longitude: number;
      privacy_notice: string;
    };
    risk_indicators: { label: string; severity: string; explanation: string }[];
    detailed_information: Record<string, string>;
    recommendation: { summary: string; action: string; severity: string };
  };
  available_ips: {
    ip_address: string;
    city: string;
    country: string;
    risk_score: number;
    risk_level: string;
    is_demo_data: boolean;
  }[];
  google_maps_configured: boolean;
  google_maps_api_key: string | null;
  user_summary: {
    monitored_transactions: number;
    high_risk_transactions: number;
  };
}

const SUMMARY_ICONS: Record<string, React.ElementType> = {
  vpn_proxy: Wifi,
  tor_node: Network,
  hosting_dc: Server,
  known_attacker: UserCheck,
  spam_source: MailWarning,
  abuse_confidence: Crosshair,
};

function useCountUp(target: number, duration = 700): number {
  const [val, setVal] = useState(0);
  const prevRef = useRef(0);

  useEffect(() => {
    const safeTarget = Number.isFinite(target) ? target : 0;
    const prefersReduced =
      typeof window !== "undefined" &&
      window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    if (prefersReduced) {
      prevRef.current = safeTarget;
      setVal(safeTarget);
      return;
    }

    const from = prevRef.current;
    const delta = safeTarget - from;
    const start = performance.now();
    let rafId = 0;

    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      const next = Math.round(from + delta * eased);
      prevRef.current = next;
      setVal(next);
      if (p < 1) {
        rafId = requestAnimationFrame(tick);
      } else {
        prevRef.current = safeTarget;
        setVal(safeTarget);
      }
    };

    rafId = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(rafId);
  }, [target, duration]);

  return val;
}

export const DashboardPage: React.FC = () => {
  const { user } = useAuth();
  const { runQuickTest, triggerAlarmTest, lastUpdateTick } = useRiskDecision();
  const [selectedIp, setSelectedIp] = useState("103.21.244.0");
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeIndicator, setActiveIndicator] = useState<string | null>(null);
  const [testingPreset, setTestingPreset] = useState<string | null>(null);
  const [liveNow, setLiveNow] = useState<Date>(() => new Date());

  useEffect(() => {
    const iv = window.setInterval(() => setLiveNow(new Date()), 1000);
    return () => window.clearInterval(iv);
  }, []);

  useEffect(() => {
    setLoading(true);
    api
      .request<DashboardOverview>(`/api/v1/dashboard/overview?ip_address=${encodeURIComponent(selectedIp)}`)
      .then(setData)
      .finally(() => setLoading(false));
  }, [selectedIp, lastUpdateTick]);

  const monitoredDisplay = useCountUp(data?.user_summary.monitored_transactions ?? 0, 720);
  const flaggedDisplay = useCountUp(data?.user_summary.high_risk_transactions ?? 0, 720);
  const riskScoreDisplay = useCountUp(data?.intel.risk_score ?? 0, 760);

  const handleQuickTest = async (preset: "normal" | "critical") => {
    setTestingPreset(preset);
    try {
      await runQuickTest(preset);
    } finally {
      setTestingPreset(null);
    }
  };

  if (loading && !data) {
    return (
      <div className="space-y-4 animate-pulse">
        <div className="h-9 rounded-lg bg-[#0d1322] border border-[#1d2842]" />
        <div className="h-12 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-8 h-52 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
          <div className="lg:col-span-4 h-52 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
        </div>
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
          <div className="lg:col-span-3 h-72 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
          <div className="lg:col-span-6 h-72 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
          <div className="lg:col-span-3 h-72 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
        </div>
      </div>
    );
  }
  if (!data) return null;

  const { intel } = data;
  const isHigh = isCriticalRisk(intel.risk_score);
  const isMed = false;
  const levelTextColor = isHigh ? "text-red-400" : "text-indigo-300";

  return (
    <div className="space-y-4">
      {/* Top Toolbar: IP selector & clear DEMO DATA label */}
      <div
        className="fs-entry-card flex flex-wrap items-center justify-between gap-3"
        style={{ "--fs-delay": "90ms" } as React.CSSProperties}
      >
        <div className="flex flex-wrap items-center gap-2.5 text-xs text-slate-400">
          {user && (
            <Link
              to="/profile"
              className="inline-flex items-center gap-2 pe-2.5 ps-1 py-0.5 rounded-full bg-[#0d1322] border border-[#1d2842] hover:border-purple-500/50 transition-colors"
            >
              <UserAvatar
                fullName={user.full_name}
                email={user.email}
                avatarUrl={user.avatar_url}
                size="xs"
              />
              <span className="text-slate-200 font-medium max-w-[140px] truncate">
                {user.full_name}
              </span>
            </Link>
          )}
          {intel.is_demo_data && (
            <span className="px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 font-semibold">
              DEMO THREAT INTELLIGENCE
            </span>
          )}
          <span className="inline-flex items-center gap-1">
            <span>Monitored Transactions:</span>{" "}
            <strong className="text-white">{monitoredDisplay}</strong>
            <span>·</span>
            <span>Flagged:</span>{" "}
            <strong className="text-red-400">{flaggedDisplay}</strong>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">Inspect IP Telemetry:</span>
          <select
            value={selectedIp}
            onChange={(e) => setSelectedIp(e.target.value)}
            className="px-3 py-1.5 rounded-lg bg-[#0d1322] border border-[#1d2842] text-xs font-mono text-slate-200 focus:outline-none focus:border-purple-500"
          >
            {data.available_ips.map((ip) => (
              <option key={ip.ip_address} value={ip.ip_address}>
                {ip.ip_address} — {ip.city}, {ip.country} ({ip.risk_score}/100)
              </option>
            ))}
          </select>
        </div>
      </div>

      {/* 2-Level Risk Approval Simulator Quick-Test Bar */}
      <div
        className="fs-entry-card bg-[#0d1322] border border-[#1d2842] rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3"
        style={{ "--fs-delay": "155ms" } as React.CSSProperties}
      >
        <div className="flex flex-wrap items-center gap-1.5 text-xs text-slate-300">
          <Zap className="w-4 h-4 text-purple-400 shrink-0" />
          <span className="font-semibold text-white">Risk Classification Simulator:</span>
          <span className="text-slate-400">
            Normal / Review Risk (0–79% Review Workflow) and Critical Risk (80–100% 5s Auto-Rejection)
          </span>
        </div>

        <div className="flex flex-wrap items-center gap-2 fs-focus-group">
          <button
            type="button"
            disabled={testingPreset !== null}
            onClick={() => handleQuickTest("normal")}
            className="fs-focus-nav px-3 py-1.5 rounded-lg bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-400/40 text-xs font-semibold text-indigo-300 transition-colors"
          >
            {testingPreset === "normal" ? "Running..." : "Test Normal / Review (45%)"}
          </button>
          <button
            type="button"
            disabled={testingPreset !== null}
            onClick={() => handleQuickTest("critical")}
            className="fs-focus-nav px-3 py-1.5 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/45 text-xs font-semibold text-red-300 transition-colors"
          >
            {testingPreset === "critical" ? "Running..." : "Test Critical Risk (92%)"}
          </button>
          <button
            type="button"
            onClick={triggerAlarmTest}
            title="Unlock & preview Web Audio security alarm"
            className="fs-focus-nav px-2.5 py-1.5 rounded-lg bg-[#141c30] hover:bg-[#1e2945] border border-[#2a395c] text-xs text-slate-300 flex items-center gap-1"
          >
            <Volume2 className="w-3.5 h-3.5 text-purple-300" />
            <span>Test Audio</span>
          </button>
          <Link
            to="/reports"
            className="fs-focus-nav px-3 py-1.5 rounded-lg bg-[#4c3599] hover:bg-[#5e42bd] text-xs font-semibold text-white inline-flex items-center gap-1.5"
          >
            <Download className="w-3.5 h-3.5" />
            <span>Fraud Incident Reports (PDF)</span>
          </Link>
        </div>
      </div>

      {/* TOP ROW: Hero Card + Risk Gauge */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 fs-focus-group">
        {/* Left Hero Card */}
        <div
          className="lg:col-span-8 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex flex-col sm:flex-row items-start sm:items-center gap-4 xl:gap-5 fs-focus-item fs-focus-critical fs-entry-card"
          style={{ "--fs-delay": "220ms" } as React.CSSProperties}
        >
          {/* Large Red Shield with Precision Security Scan Beam */}
          <div className="relative w-20 h-20 xl:w-24 xl:h-24 shrink-0 flex items-center justify-center overflow-hidden rounded-2xl">
            <svg viewBox="0 0 96 96" className="w-full h-full drop-shadow-[0_0_18px_rgba(239,68,68,0.28)]">
              <path
                d="M48 8L14 22V46C14 68 29 84 48 90C67 84 82 68 82 46V22L48 8Z"
                fill="#ef4444"
                fillOpacity="0.08"
                stroke="#ef4444"
                strokeWidth="4"
                strokeLinejoin="round"
              />
            </svg>
            <div
              aria-hidden="true"
              className="fs-shield-scan pointer-events-none absolute inset-x-3 h-[2px] rounded-full bg-gradient-to-r from-transparent via-red-400 to-transparent shadow-[0_0_10px_rgba(248,113,113,0.9)]"
            />
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="relative">
                <Search className="w-8 h-8 xl:w-10 xl:h-10 text-red-500 stroke-[2.5]" />
                <span className="absolute left-[10px] xl:left-[13px] top-[5px] xl:top-[7px] text-[11px] xl:text-xs font-extrabold text-red-400">
                  !
                </span>
              </div>
            </div>
          </div>

          <div className="flex-1 min-w-0">
            <div className="inline-flex items-center gap-1.5 text-[11px] font-bold tracking-widest text-red-400 uppercase mb-1">
              <ShieldAlert className="w-3.5 h-3.5" />
              <span>Fraud Detection</span>
            </div>
            <h1 className="text-2xl xl:text-3xl font-bold tracking-tight text-white">Fraud Detection</h1>
            <p className="text-xs xl:text-sm text-slate-400 mt-1 max-w-xl">
              Identify suspicious activity and high-risk IP addresses in real-time to protect your
              financial platform.
            </p>

            {/* Inline 3-metric bar */}
            <div className="mt-4 inline-flex flex-wrap items-center gap-x-4 gap-y-2 px-3.5 xl:px-4 py-2.5 xl:py-3 rounded-lg bg-[#080c17] border border-[#1b253d] max-w-full">
              <div>
                <div className="text-[11px] text-slate-400 flex items-center gap-1">
                  <span>IP Address</span>
                </div>
                <div className="text-xs xl:text-sm font-mono font-semibold text-blue-400 mt-0.5 whitespace-nowrap">
                  {intel.ip_address}
                </div>
              </div>
              <div className="border-l border-[#1b253d] pl-3.5 xl:pl-5">
                <div className="text-[11px] text-slate-400">Risk Score</div>
                <div className={`text-xs xl:text-sm font-bold mt-0.5 whitespace-nowrap ${levelTextColor}`}>
                  {riskScoreDisplay} / 100
                </div>
              </div>
              <div className="border-l border-[#1b253d] pl-3.5 xl:pl-5">
                <div className="text-[11px] text-slate-400">Risk Level</div>
                <div className={`text-xs xl:text-sm font-bold mt-0.5 whitespace-nowrap ${levelTextColor}`}>
                  {intel.risk_level}
                </div>
              </div>
            </div>
          </div>

          {/* Right-side Enterprise Neural Telemetry & Orbital HUD */}
          <div
            className={`fs-keep-dark relative overflow-hidden flex items-center gap-3.5 px-4 py-3.5 xl:px-5 xl:py-4 rounded-2xl border shrink-0 transition-colors max-w-full ${
              isHigh
                ? "bg-gradient-to-br from-[#1b0910]/95 via-[#13070c]/95 to-[#0b0609]/95 border-red-500/45 shadow-[0_0_32px_rgba(239,68,68,0.18)]"
                : "bg-gradient-to-br from-[#0d152a]/95 via-[#0a1020]/95 to-[#070b17]/95 border-indigo-500/40 shadow-[0_0_32px_rgba(99,102,241,0.18)]"
            }`}
          >
            {/* Subtle horizontal laser scan sheen */}
            <div
              aria-hidden="true"
              className={`fs-hud-scan pointer-events-none absolute inset-y-0 left-0 w-16 bg-gradient-to-r from-transparent ${
                isHigh ? "via-red-400/10" : "via-sky-400/12"
              } to-transparent skew-x-[-18deg]`}
            />

            {/* Precision Gyroscopic Orbital Core */}
            <div className="relative w-16 h-16 xl:w-[74px] xl:h-[74px] flex items-center justify-center shrink-0">
              <svg viewBox="0 0 80 80" className="absolute inset-0 w-full h-full pointer-events-none">
                {/* Outer dotted track */}
                <circle
                  cx="40"
                  cy="40"
                  r="35"
                  fill="none"
                  stroke={isHigh ? "rgba(248,113,113,0.22)" : "rgba(129,140,248,0.22)"}
                  strokeWidth="1"
                  strokeDasharray="2 4"
                />
                {/* Clockwise segmented orbital arc with tracking node */}
                <g className="fs-orbit-cw" style={{ transformOrigin: "40px 40px" }}>
                  <circle
                    cx="40"
                    cy="40"
                    r="29"
                    fill="none"
                    stroke={isHigh ? "rgba(248,113,113,0.75)" : "rgba(56,189,248,0.75)"}
                    strokeWidth="1.75"
                    strokeLinecap="round"
                    strokeDasharray="46 136"
                  />
                  <circle
                    cx="40"
                    cy="11"
                    r="2.6"
                    fill={isHigh ? "#fca5a5" : "#7dd3fc"}
                  />
                </g>
                {/* Counter-clockwise inner telemetry ring */}
                <g className="fs-orbit-ccw" style={{ transformOrigin: "40px 40px" }}>
                  <circle
                    cx="40"
                    cy="40"
                    r="20"
                    fill="none"
                    stroke={isHigh ? "rgba(239,68,68,0.55)" : "rgba(139,92,246,0.6)"}
                    strokeWidth="1.4"
                    strokeLinecap="round"
                    strokeDasharray="28 98"
                  />
                  <circle
                    cx="60"
                    cy="40"
                    r="2"
                    fill={isHigh ? "#ef4444" : "#a78bfa"}
                  />
                </g>
              </svg>

              {/* Soft pulse + Shield Vector Core */}
              <span
                className={`fs-radar-ping absolute w-6 h-6 rounded-full ${
                  isHigh ? "bg-red-500/30" : "bg-sky-400/25"
                }`}
              />
              <div
                className={`relative w-6 h-6 rounded-full border flex items-center justify-center ${
                  isHigh
                    ? "bg-red-500/20 border-red-400/60 shadow-[0_0_16px_rgba(248,113,113,0.65)]"
                    : "bg-indigo-500/20 border-sky-400/60 shadow-[0_0_16px_rgba(56,189,248,0.55)]"
                }`}
              >
                <span
                  className={`w-2 h-2 rounded-full ${
                    isHigh ? "bg-red-400" : "bg-sky-300"
                  }`}
                />
              </div>
            </div>

            {/* Live AI Telemetry Pulse Waveform & Status Header */}
            <div className="relative z-10 min-w-[136px] space-y-2">
              <div className="flex items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-[11px] font-extrabold tracking-wider uppercase">
                  <span
                    className={`w-2 h-2 rounded-full animate-pulse ${
                      isHigh
                        ? "bg-red-400 shadow-[0_0_8px_rgba(248,113,113,0.9)]"
                        : "bg-emerald-400 shadow-[0_0_8px_rgba(52,211,153,0.9)]"
                    }`}
                  />
                  <span className={isHigh ? "text-red-300" : "text-sky-200"}>
                    {isHigh ? "CRITICAL" : "NORMAL"}
                  </span>
                </div>
                <span
                  className={`text-[9.5px] font-mono px-1.5 py-0.5 rounded border ${
                    isHigh
                      ? "bg-red-500/15 border-red-500/35 text-red-300"
                      : "bg-indigo-500/15 border-indigo-400/35 text-indigo-200"
                  }`}
                >
                  AI TELEMETRY
                </span>
              </div>

              {/* Ascending Neon Threat Trend Arrow + Digital Data Matrix */}
              <div className="relative h-12 w-[158px] rounded-lg bg-[#040205] border border-white/10 px-1.5 py-1 overflow-hidden shadow-inner">
                <svg viewBox="0 0 152 46" className="w-full h-full overflow-visible">
                  <defs>
                    <linearGradient id="fsTrendFade" x1="0" y1="0" x2="0" y2="1">
                      <stop offset="0%" stopColor={isHigh ? "#ff2e43" : "#38bdf8"} stopOpacity="0.88" />
                      <stop offset="55%" stopColor={isHigh ? "#dc2626" : "#6366f1"} stopOpacity="0.38" />
                      <stop offset="100%" stopColor={isHigh ? "#450a0a" : "#090d16"} stopOpacity="0.02" />
                    </linearGradient>
                    <clipPath id="fsTrendAreaClip">
                      <path d="M10 41 L28 31 L44 34 L66 23 L82 26 L104 14 L119 17 L136 8 L136 46 L10 46 Z" />
                    </clipPath>
                  </defs>

                  {/* Clipped vertical digital data-stream columns beneath the rising trend line */}
                  <g clipPath="url(#fsTrendAreaClip)">
                    <rect x="10" y="6" width="128" height="40" fill="url(#fsTrendFade)" opacity="0.22" />
                    {Array.from({ length: 24 }).map((_, i) => {
                      const xPos = 12 + i * 5.2;
                      return (
                        <line
                          key={i}
                          x1={xPos}
                          y1="6"
                          x2={xPos}
                          y2="46"
                          stroke={isHigh ? "#ff3b4e" : "#38bdf8"}
                          strokeWidth={i % 3 === 0 ? "1.4" : "0.9"}
                          strokeDasharray={i % 2 === 0 ? "2 1.4" : "1.2 1.6"}
                          className="fs-matrix-col"
                          style={{ animationDelay: `${(i % 6) * 240}ms` }}
                        />
                      );
                    })}
                  </g>

                  {/* Outer soft neon glow under ascending zigzag shaft */}
                  <path
                    d="M10 41 L28 31 L44 34 L66 23 L82 26 L104 14 L119 17 L135 8"
                    fill="none"
                    stroke={isHigh ? "rgba(255, 42, 67, 0.42)" : "rgba(56, 189, 248, 0.38)"}
                    strokeWidth="4.4"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />

                  {/* Muted static base contour */}
                  <path
                    d="M10 41 L28 31 L44 34 L66 23 L82 26 L104 14 L119 17 L135 8"
                    fill="none"
                    stroke={isHigh ? "rgba(255, 92, 108, 0.45)" : "rgba(125, 211, 252, 0.42)"}
                    strokeWidth="1.5"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                  />

                  {/* Luminous flowing neon trace beam climbing into arrowhead */}
                  <path
                    d="M10 41 L28 31 L44 34 L66 23 L82 26 L104 14 L119 17 L135 8"
                    fill="none"
                    stroke={isHigh ? "#ff8592" : "#bae6fd"}
                    strokeWidth="2.1"
                    strokeLinecap="round"
                    strokeLinejoin="round"
                    className="fs-trace-flow"
                  />

                  {/* Highlighted hollow neon angled arrowhead at top-right */}
                  <g className="fs-arrow-pulse">
                    <polygon
                      points="129,9 146,3 141,15"
                      fill={isHigh ? "rgba(255, 38, 64, 0.18)" : "rgba(56, 189, 248, 0.18)"}
                      stroke={isHigh ? "#ff475b" : "#38bdf8"}
                      strokeWidth="2.8"
                      strokeLinejoin="round"
                      opacity="0.45"
                    />
                    <polygon
                      points="129,9 146,3 141,15"
                      fill="none"
                      stroke={isHigh ? "#ff9ca8" : "#e0f2fe"}
                      strokeWidth="1.6"
                      strokeLinejoin="round"
                    />
                  </g>
                </svg>
              </div>

              {/* Micro Engine Telemetry Strip */}
              <div className="flex items-center justify-between text-[9.5px] font-mono text-slate-400">
                <span>ML · GRAPH · RULE</span>
                <span className={isHigh ? "text-red-300 font-semibold" : "text-emerald-300 font-semibold"}>
                  ACTIVE
                </span>
              </div>
            </div>
          </div>
        </div>

        {/* Right Risk Score Gauge Card */}
        <div
          className="lg:col-span-4 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex items-center justify-center min-h-[210px] fs-focus-item fs-entry-card"
          style={{ "--fs-delay": "290ms" } as React.CSSProperties}
        >
          <RiskGauge score={intel.risk_score} riskLevel={intel.risk_level} />
        </div>
      </div>

      {/* MIDDLE ROW: Risk Summary | Geo Location (Google Maps) | Risk Indicators */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 fs-focus-group">
        {/* Risk Summary Panel */}
        <div
          className="lg:col-span-3 bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 fs-focus-item fs-entry-card"
          style={{ "--fs-delay": "360ms" } as React.CSSProperties}
        >
          <div className="flex items-center gap-2 text-xs font-bold tracking-wider uppercase text-slate-300 mb-3">
            <ShieldAlert className="w-4 h-4 text-red-400" />
            <span>Risk Summary</span>
          </div>
          <div className="divide-y divide-[#182238]">
            {intel.risk_summary.map((item) => {
              const Icon = SUMMARY_ICONS[item.key] || AlertTriangle;
              const badgeCls =
                item.status === "danger"
                  ? "bg-red-500/15 text-red-400 border-red-500/25"
                  : item.status === "warning"
                  ? "bg-orange-500/15 text-orange-400 border-orange-500/25"
                  : "bg-emerald-500/15 text-emerald-400 border-emerald-500/25";
              return (
                <div key={item.key} className="py-2.5 flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-[11.5px] text-slate-300 whitespace-nowrap">
                    <Icon className="w-3.5 h-3.5 text-slate-400 shrink-0" />
                    <span>{item.label}</span>
                  </div>
                  <span
                    className={`px-2 py-0.5 rounded text-[11px] font-semibold border shrink-0 ${badgeCls}`}
                  >
                    {item.value}
                  </span>
                </div>
              );
            })}
          </div>
        </div>

        {/* Location Panel with Google Maps */}
        <div
          className="lg:col-span-6 bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 flex flex-col justify-between fs-focus-item fs-entry-card"
          style={{ "--fs-delay": "425ms" } as React.CSSProperties}
        >
          <div className="flex items-center justify-between mb-3">
            <div className="flex items-center gap-2.5 text-xs font-bold tracking-wider uppercase text-slate-300">
              <Globe className="w-4 h-4 text-blue-400" />
              <span>Location</span>
              <div className="w-16 h-7 rounded-md overflow-hidden border border-blue-500/35 bg-[#060913] shrink-0 shadow-[0_0_10px_rgba(59,130,246,0.2)]">
                <video
                  src="/videos/location_preview.mp4"
                  autoPlay
                  loop
                  muted
                  playsInline
                  className="w-full h-full object-cover pointer-events-none"
                />
              </div>
            </div>
            <span
              className="text-slate-400 flex items-center"
              title={intel.geo_location.privacy_notice || "Approximate IP Location"}
            >
              <Info className="w-3.5 h-3.5 text-slate-500" />
            </span>
          </div>

          <GoogleGeoMap
            apiKey={data.google_maps_api_key}
            latitude={intel.geo_location.latitude}
            longitude={intel.geo_location.longitude}
            city={intel.geo_location.city}
            region={intel.geo_location.region}
            country={intel.geo_location.country}
            ipAddress={intel.ip_address}
            riskLevel={intel.risk_level}
          />

          <div className="grid grid-cols-5 gap-2 pt-3 mt-3 border-t border-[#182238] text-xs">
            <div>
              <div className="text-[11px] text-slate-400">Country</div>
              <div className="font-semibold text-white mt-0.5 truncate">
                {intel.geo_location.country}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">Region</div>
              <div className="font-semibold text-white mt-0.5 truncate">
                {intel.geo_location.region}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">City</div>
              <div className="font-semibold text-white mt-0.5 truncate">
                {intel.geo_location.city}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">Latitude</div>
              <div className="font-mono font-semibold text-white mt-0.5">
                {intel.geo_location.latitude.toFixed(4)}
              </div>
            </div>
            <div>
              <div className="text-[11px] text-slate-400">Longitude</div>
              <div className="font-mono font-semibold text-white mt-0.5">
                {intel.geo_location.longitude.toFixed(4)}
              </div>
            </div>
          </div>
        </div>

        {/* Risk Indicators Panel */}
        <div
          className="lg:col-span-3 bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 fs-focus-item fs-entry-card"
          style={{ "--fs-delay": "490ms" } as React.CSSProperties}
        >
          <div className="flex items-center gap-2 text-xs font-bold tracking-wider uppercase text-slate-300 mb-4">
            <Crosshair className="w-4 h-4 text-blue-400" />
            <span>Risk Indicators</span>
          </div>
          <div className="divide-y divide-[#182238]">
            {intel.risk_indicators.map((ind) => {
              const sevLower = ind.severity.toLowerCase();
              const dotCls =
                sevLower === "high" || sevLower === "listed"
                  ? "bg-red-500"
                  : sevLower === "medium"
                  ? "bg-orange-400"
                  : "bg-emerald-500";
              const textCls =
                sevLower === "high" || sevLower === "listed"
                  ? "text-red-400"
                  : sevLower === "medium"
                  ? "text-orange-400"
                  : "text-emerald-400";
              const expanded = activeIndicator === ind.label;
              return (
                <div key={ind.label} className="py-2.5">
                  <button
                    type="button"
                    onClick={() => setActiveIndicator(expanded ? null : ind.label)}
                    className="w-full flex items-center justify-between text-xs text-left hover:opacity-90"
                    title="Click for explanation"
                  >
                    <span className="text-slate-300">{ind.label}</span>
                    <span className={`inline-flex items-center gap-1.5 font-semibold ${textCls}`}>
                      <span className={`w-2 h-2 rounded-full ${dotCls}`} />
                      {ind.severity}
                    </span>
                  </button>
                  {expanded && (
                    <p className="mt-1.5 text-[11px] text-slate-400 leading-relaxed bg-[#080c17] p-2 rounded border border-[#182238]">
                      {ind.explanation}
                    </p>
                  )}
                </div>
              );
            })}
          </div>
        </div>
      </div>

      {/* BOTTOM ROW: Detailed Information + Recommendation */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 fs-focus-group">
        {/* Detailed Information */}
        <div
          className="lg:col-span-7 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 fs-focus-item fs-entry-card"
          style={{ "--fs-delay": "550ms" } as React.CSSProperties}
        >
          <div className="flex items-center gap-2 text-xs font-bold tracking-wider uppercase text-slate-300 mb-4">
            <Info className="w-4 h-4 text-blue-400" />
            <span>Detailed Information</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-2 gap-x-8 gap-y-2.5 text-xs">
            {[
              ["IP Address", intel.detailed_information.ip_address],
              ["Domain", intel.detailed_information.domain],
              ["ASN", intel.detailed_information.asn],
              ["Time Zone", intel.detailed_information.timezone],
              ["ISP / Organization", intel.detailed_information.isp_org],
              [
                "Local Time",
                formatTimeInZone(liveNow, intel.detailed_information.timezone) ||
                  intel.detailed_information.local_time,
              ],
              ["Connection Type", intel.detailed_information.connection_type],
              ["IP Age", intel.detailed_information.ip_age],
              ["Usage Type", intel.detailed_information.usage_type],
              ["Last Seen", `Live · ${formatLocalTime(liveNow)}`],
            ].map(([label, value]) => (
              <div
                key={label}
                className="flex items-center justify-between py-1.5 border-b border-[#161f33]"
              >
                <span className="text-slate-400">{label}</span>
                <span className="text-slate-100 font-medium font-mono text-right">{value}</span>
              </div>
            ))}
          </div>
        </div>

        {/* Recommendation Card */}
        <div
          className="lg:col-span-5 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex flex-col justify-between fs-focus-item fs-entry-card"
          style={{ "--fs-delay": "610ms" } as React.CSSProperties}
        >
          <div className="flex items-center gap-2 text-xs font-bold tracking-wider uppercase text-slate-300 mb-4">
            <ShieldCheck className="w-4 h-4 text-slate-300" />
            <span>Recommendation</span>
          </div>

          <div className="flex items-center gap-5 my-auto py-2">
            <div
              className={`w-16 h-16 rounded-full flex items-center justify-center shrink-0 border-2 ${
                isHigh
                  ? "bg-red-500/10 border-red-500/50 shadow-[0_0_24px_rgba(239,68,68,0.25)]"
                  : isMed
                  ? "bg-orange-500/10 border-orange-500/50"
                  : "bg-emerald-500/10 border-emerald-500/50"
              }`}
            >
              <ShieldCheck
                className={`w-8 h-8 ${
                  isHigh ? "text-red-500" : isMed ? "text-orange-400" : "text-emerald-400"
                }`}
              />
            </div>

            <div className="space-y-2">
              <p className="text-xs text-slate-300 leading-relaxed">
                {intel.recommendation.summary}
              </p>
              <div className="text-xs">
                <div className={`font-bold ${levelTextColor}`}>{intel.recommendation.action}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
