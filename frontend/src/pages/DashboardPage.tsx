import React, { useEffect, useState } from "react";
import {
  AlertTriangle,
  Crosshair,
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
import { useRiskDecision } from "../context/RiskDecisionContext";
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

function useCountUp(target: number, duration = 620): number {
  const [val, setVal] = useState(0);
  useEffect(() => {
    const start = performance.now();
    let raf = 0;
    const tick = (now: number) => {
      const p = Math.min(1, (now - start) / duration);
      const eased = 1 - Math.pow(1 - p, 3);
      setVal(Math.round(target * eased));
      if (p < 1) raf = requestAnimationFrame(tick);
    };
    raf = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf);
  }, [target, duration]);
  return val;
}

export const DashboardPage: React.FC = () => {
  const { runQuickTest, triggerAlarmTest, lastUpdateTick } = useRiskDecision();
  const [selectedIp, setSelectedIp] = useState("103.21.244.0");
  const [data, setData] = useState<DashboardOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [activeIndicator, setActiveIndicator] = useState<string | null>(null);
  const [testingPreset, setTestingPreset] = useState<string | null>(null);

  useEffect(() => {
    setLoading(true);
    api
      .request<DashboardOverview>(`/api/v1/dashboard/overview?ip_address=${encodeURIComponent(selectedIp)}`)
      .then(setData)
      .finally(() => setLoading(false));
  }, [selectedIp, lastUpdateTick]);

  const animatedMonitored = useCountUp(data?.user_summary.monitored_transactions ?? 0);
  const animatedFlagged = useCountUp(data?.user_summary.high_risk_transactions ?? 0);
  const animatedHeroRisk = useCountUp(data?.intel.risk_score ?? 0);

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
        <div className="h-9 rounded-lg bg-[#0d1322] border border-[#1d2842] w-full opacity-75" />
        <div className="h-12 rounded-xl bg-[#0d1322] border border-[#1d2842] w-full opacity-80" />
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
        style={{ "--fs-stagger": 0 } as React.CSSProperties}
        className="flex flex-wrap items-center justify-between gap-3 fs-bento-enter"
      >
        <div className="flex items-center gap-2 text-xs text-slate-400">
          {intel.is_demo_data && (
            <span className="px-2 py-0.5 rounded bg-amber-500/15 border border-amber-500/30 text-amber-300 font-semibold">
              DEMO
            </span>
          )}
          <span>
            Monitored:{" "}
            <strong className="text-white tabular-nums">{animatedMonitored}</strong> · Flagged:{" "}
            <strong className="text-red-400 tabular-nums">{animatedFlagged}</strong>
          </span>
        </div>

        <div className="flex items-center gap-2">
          <span className="text-xs text-slate-400">IP:</span>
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
        style={{ "--fs-stagger": 1 } as React.CSSProperties}
        className="bg-[#0d1322] border border-[#1d2842] rounded-xl px-4 py-3 flex flex-wrap items-center justify-between gap-3 fs-bento-enter"
      >
        <div className="flex items-center gap-2 text-xs text-slate-300">
          <Zap className="w-4 h-4 text-purple-400 shrink-0" />
          <span className="font-semibold text-white">Risk Simulator</span>
        </div>

        <div className="flex flex-wrap items-center gap-2 fs-focus-group">
          <button
            type="button"
            disabled={testingPreset !== null}
            onClick={() => handleQuickTest("normal")}
            className="fs-focus-nav px-3 py-1.5 rounded-lg bg-indigo-500/15 hover:bg-indigo-500/25 border border-indigo-400/40 text-xs font-semibold text-indigo-300 transition-colors"
          >
            {testingPreset === "normal" ? "Running..." : "Normal (45%)"}
          </button>
          <button
            type="button"
            disabled={testingPreset !== null}
            onClick={() => handleQuickTest("critical")}
            className="fs-focus-nav px-3 py-1.5 rounded-lg bg-red-500/15 hover:bg-red-500/25 border border-red-500/45 text-xs font-semibold text-red-300 transition-colors"
          >
            {testingPreset === "critical" ? "Running..." : "Critical (92%)"}
          </button>
          <button
            type="button"
            onClick={triggerAlarmTest}
            title="Preview alarm"
            className="fs-focus-nav px-2.5 py-1.5 rounded-lg bg-[#141c30] hover:bg-[#1e2945] border border-[#2a395c] text-xs text-slate-300 flex items-center gap-1"
          >
            <Volume2 className="w-3.5 h-3.5 text-purple-300" />
            <span>Audio</span>
          </button>
        </div>
      </div>

      {/* TOP ROW: Hero Card + Risk Gauge (Recreates Image 1) */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 fs-focus-group">
        {/* Left Hero Card */}
        <div
          style={{ "--fs-stagger": 2 } as React.CSSProperties}
          className="lg:col-span-8 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex flex-col xl:flex-row items-start xl:items-center justify-between gap-4 fs-focus-item fs-focus-critical fs-bento-enter"
        >
          {/* Large Red Shield with Magnifying Glass + Exclamation */}
          <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
            <svg viewBox="0 0 96 96" className="w-24 h-24 drop-shadow-[0_0_18px_rgba(239,68,68,0.28)]">
              <path
                d="M48 8L14 22V46C14 68 29 84 48 90C67 84 82 68 82 46V22L48 8Z"
                fill="#ef4444"
                fillOpacity="0.08"
                stroke="#ef4444"
                strokeWidth="4"
                strokeLinejoin="round"
              />
            </svg>
            <div className="absolute inset-0 flex items-center justify-center">
              <div className="relative">
                <Search className="w-10 h-10 text-red-500 stroke-[2.5]" />
                <span className="absolute left-[13px] top-[7px] text-xs font-extrabold text-red-400">
                  !
                </span>
              </div>
            </div>
          </div>

          <div className="flex-1 min-w-0">
            <h1 className="text-3xl font-bold tracking-tight text-white">Fraud Detection</h1>

            {/* Inline 3-metric bar */}
            <div className="mt-4 inline-flex flex-wrap items-center gap-4 px-3.5 py-2.5 rounded-lg bg-[#080c17] border border-[#1b253d] max-w-full">
              <div>
                <div className="text-[11px] text-slate-400 flex items-center gap-1">
                  <span>IP Address</span>
                </div>
                <div className="text-xs sm:text-sm font-mono font-semibold text-blue-400 mt-0.5">
                  {intel.ip_address}
                </div>
              </div>
              <div className="border-l border-[#1b253d] pl-4">
                <div className="text-[11px] text-slate-400">Risk Score</div>
                <div className={`text-xs sm:text-sm font-bold mt-0.5 tabular-nums ${levelTextColor}`}>
                  {animatedHeroRisk} / 100
                </div>
              </div>
              <div className="border-l border-[#1b253d] pl-4">
                <div className="text-[11px] text-slate-400">Risk Level</div>
                <div className={`text-xs sm:text-sm font-bold mt-0.5 ${levelTextColor}`}>
                  {intel.risk_level}
                </div>
              </div>
            </div>
          </div>

          {/* Right-side Continuous Risk-Reactive Telemetry Radar */}
          <div
            className={`hidden md:flex items-center gap-4 px-4 py-3 rounded-xl border shrink-0 transition-colors duration-300 ${
              isHigh
                ? "bg-red-950/20 border-red-500/35 shadow-[0_0_28px_rgba(239,68,68,0.14)]"
                : "bg-[#080d1b]/90 border-indigo-500/30 shadow-[0_0_24px_rgba(99,102,241,0.12)]"
            }`}
          >
            {/* Concentric Radar Sweep */}
            <div className="relative w-24 h-24 shrink-0 flex items-center justify-center">
              <div
                className={`absolute inset-0 rounded-full border ${
                  isHigh ? "border-red-500/30" : "border-indigo-400/25"
                }`}
              />
              <div
                className={`absolute inset-2.5 rounded-full border border-dashed fs-radar-ring-rev ${
                  isHigh ? "border-red-400/45" : "border-purple-400/40"
                }`}
              />
              <div
                style={
                  {
                    "--fs-radar-speed": isHigh ? "2.1s" : "4.2s",
                    background: isHigh
                      ? "conic-gradient(from 0deg, rgba(239,68,68,0.42) 0deg, rgba(239,68,68,0) 75deg, transparent 360deg)"
                      : "conic-gradient(from 0deg, rgba(99,102,241,0.38) 0deg, rgba(99,102,241,0) 75deg, transparent 360deg)",
                  } as React.CSSProperties
                }
                className="absolute inset-1 rounded-full fs-radar-sweep"
              />
              <div
                className={`relative w-3 h-3 rounded-full ${
                  isHigh
                    ? "bg-red-500 shadow-[0_0_14px_#ef4444] animate-ping"
                    : "bg-indigo-400 shadow-[0_0_12px_#818cf8] animate-pulse"
                }`}
              />
              <div
                className={`absolute w-2.5 h-2.5 rounded-full ${
                  isHigh ? "bg-red-400" : "bg-indigo-300"
                }`}
              />
            </div>

            {/* Live Signal Waveform + Status */}
            <div className="space-y-2 min-w-[96px]">
              <div className="flex items-center gap-1.5">
                <span
                  className={`w-1.5 h-1.5 rounded-full ${
                    isHigh ? "bg-red-400 animate-ping" : "bg-indigo-400 animate-pulse"
                  }`}
                />
                <span
                  className={`text-[10px] font-bold uppercase tracking-wider ${
                    isHigh ? "text-red-300" : "text-indigo-300"
                  }`}
                >
                  {isHigh ? "Critical" : "Normal"}
                </span>
              </div>

              <div className="flex items-end gap-1 h-9">
                {(isHigh
                  ? [0.95, 0.6, 1, 0.75, 0.9, 0.55, 0.85]
                  : [0.45, 0.7, 0.5, 0.8, 0.55, 0.65, 0.4]
                ).map((h, i) => (
                  <span
                    key={i}
                    style={
                      {
                        height: `${Math.round(h * 100)}%`,
                        "--fs-wave-speed": isHigh ? `${0.62 + (i % 3) * 0.14}s` : `${1.15 + (i % 3) * 0.22}s`,
                        "--fs-wave-delay": `${i * 85}ms`,
                      } as React.CSSProperties
                    }
                    className={`w-1.5 rounded-full fs-wave-bar ${
                      isHigh
                        ? "bg-gradient-to-t from-red-600 to-rose-400"
                        : "bg-gradient-to-t from-indigo-600 to-purple-400"
                    }`}
                  />
                ))}
              </div>
            </div>
          </div>
        </div>

        {/* Right Risk Score Gauge Card */}
        <div
          style={{ "--fs-stagger": 3 } as React.CSSProperties}
          className="lg:col-span-4 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex items-center justify-center min-h-[210px] fs-focus-item fs-bento-enter"
        >
          <RiskGauge score={intel.risk_score} riskLevel={intel.risk_level} />
        </div>
      </div>

      {/* MIDDLE ROW: Risk Summary | Geo Location (Google Maps) | Risk Indicators */}
      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 fs-focus-group">
        {/* Risk Summary Panel */}
        <div
          style={{ "--fs-stagger": 4 } as React.CSSProperties}
          className="lg:col-span-3 bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 fs-focus-item fs-bento-enter"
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
          style={{ "--fs-stagger": 5 } as React.CSSProperties}
          className="lg:col-span-6 bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 flex flex-col justify-between fs-focus-item fs-bento-enter"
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
          style={{ "--fs-stagger": 6 } as React.CSSProperties}
          className="lg:col-span-3 bg-[#0d1322] border border-[#1d2842] rounded-xl p-4 fs-focus-item fs-bento-enter"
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
          style={{ "--fs-stagger": 7 } as React.CSSProperties}
          className="lg:col-span-7 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 fs-focus-item fs-bento-enter"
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
              ["Local Time", intel.detailed_information.local_time],
              ["Connection Type", intel.detailed_information.connection_type],
              ["IP Age", intel.detailed_information.ip_age],
              ["Usage Type", intel.detailed_information.usage_type],
              ["Last Seen", intel.detailed_information.last_seen],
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
          style={{ "--fs-stagger": 8 } as React.CSSProperties}
          className="lg:col-span-5 bg-[#0d1322] border border-[#1d2842] rounded-xl p-5 flex flex-col justify-between fs-focus-item fs-bento-enter"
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
