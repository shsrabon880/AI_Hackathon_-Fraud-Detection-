import React, { useEffect, useMemo, useRef, useState } from "react";
import { useTheme } from "../context/ThemeContext";

interface CircularVaultTransitionProps {
  userName?: string;
  onComplete: () => void;
}

const TOTAL_DURATION_MS = 2000;
const INTERACTIVE_AT_MS = 1460;

function clamp01(val: number): number {
  return Math.max(0, Math.min(1, val));
}

function easeOutCubic(t: number): number {
  const x = clamp01(t);
  return 1 - Math.pow(1 - x, 3);
}

function easeInOutCubic(t: number): number {
  const x = clamp01(t);
  return x < 0.5 ? 4 * x * x * x : 1 - Math.pow(-2 * x + 2, 3) / 2;
}

function easeInCubic(t: number): number {
  const x = clamp01(t);
  return x * x * x;
}

/**
 * Full-screen 4-phase circular mechanical security vault opening animation
 * played exclusively on fresh authenticated login (~2.0s), revealing the real
 * Dashboard directly through the expanding vault aperture.
 */
export const CircularVaultTransition: React.FC<CircularVaultTransitionProps> = ({
  userName,
  onComplete,
}) => {
  const { theme } = useTheme();
  const isLight = theme === "light";

  const onCompleteRef = useRef(onComplete);
  onCompleteRef.current = onComplete;

  const [interactivePassThrough, setInteractivePassThrough] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);

  const backdropRef = useRef<HTMLDivElement | null>(null);
  const vaultStageRef = useRef<HTMLDivElement | null>(null);
  const chamberPlateRef = useRef<SVGCircleElement | null>(null);
  const chamberGlowRef = useRef<SVGCircleElement | null>(null);
  const portalFlashRef = useRef<HTMLDivElement | null>(null);

  const firstName = useMemo(() => {
    const clean = (userName || "").trim();
    return clean ? clean.split(/\s+/)[0] : "Operator";
  }, [userName]);

  // Precompute precision 60-tick dial coordinates inside the 420x420 viewBox
  const ticks = useMemo(() => {
    return Array.from({ length: 60 }, (_, idx) => {
      const deg = idx * 6;
      const rad = (deg * Math.PI) / 180;
      const major = idx % 5 === 0;
      const cardinal = idx % 15 === 0;
      const r1 = cardinal ? 142 : major ? 147 : 151;
      const r2 = 160;
      return {
        idx,
        x1: +(210 + r1 * Math.cos(rad)).toFixed(2),
        y1: +(210 + r1 * Math.sin(rad)).toFixed(2),
        x2: +(210 + r2 * Math.cos(rad)).toFixed(2),
        y2: +(210 + r2 * Math.sin(rad)).toFixed(2),
        major,
        cardinal,
      };
    });
  }, []);

  const outerNotches = useMemo(() => {
    return Array.from({ length: 24 }, (_, idx) => idx * 15);
  }, []);

  const irisAngles = useMemo(() => [0, 60, 120, 180, 240, 300], []);

  useEffect(() => {
    const prefersReduced =
      typeof window !== "undefined" &&
      typeof window.matchMedia === "function" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    if (prefersReduced) {
      setReducedMotion(true);
      setInteractivePassThrough(true);
      const t = window.setTimeout(() => {
        onCompleteRef.current();
      }, 240);
      return () => window.clearTimeout(t);
    }

    let rafId = 0;
    let finished = false;
    const start = performance.now();

    const finish = () => {
      if (finished) return;
      finished = true;
      if (rafId) window.cancelAnimationFrame(rafId);
      onCompleteRef.current();
    };

    const interactiveTimer = window.setTimeout(() => {
      setInteractivePassThrough(true);
    }, INTERACTIVE_AT_MS);

    // Failsafe cleanup in case tab backgrounding throttles requestAnimationFrame
    const safetyTimer = window.setTimeout(finish, TOTAL_DURATION_MS + 160);

    const tick = (now: number) => {
      const elapsed = now - start;
      const progress = clamp01(elapsed / TOTAL_DURATION_MS);

      // Phase timings (ms):
      // 0 - 400ms   : Vault Appearance
      // 400 - 1000ms: Mechanical Rotation & Iris Prime (CSS GPU keyframes)
      // 1000 - 1550ms: Aperture Expansion & Camera Zoom through Center
      // 1550 - 2000ms: Dashboard Reveal & Smooth Dissolve
      const pAppear = easeOutCubic(elapsed / 360);
      const pFadeIn = easeOutCubic(elapsed / 160);
      const pOpen = easeInCubic((elapsed - 940) / 720);
      const pHoleBlend = easeInOutCubic((elapsed - 920) / 420);
      const pChamberOpen = 1 - easeOutCubic((elapsed - 920) / 240);
      const pFadeOut = elapsed <= 1500 ? 1 : 1 - easeOutCubic((elapsed - 1500) / 480);

      const vw = window.innerWidth || 1280;
      const vh = window.innerHeight || 720;
      const baseDiam = Math.min(400, Math.max(245, 0.56 * Math.min(vw, vh)));
      const baseRadius = baseDiam / 2;
      const baseScale = 0.84 + pAppear * 0.16;
      const zoomScale = pOpen > 0 ? baseScale + pOpen * 6.6 : baseScale;

      // Keep transparent aperture synchronized right inside the circular vault inner rim
      const innerRimPx = 0.53 * baseRadius * zoomScale;
      const maxViewportRadius = Math.hypot(vw, vh) * 0.72;
      const portalRadiusPx =
        pHoleBlend > 0
          ? Math.min(maxViewportRadius * 1.15, pHoleBlend * innerRimPx)
          : 0;

      if (backdropRef.current) {
        backdropRef.current.style.opacity = String(clamp01(pFadeIn * pFadeOut));
        backdropRef.current.style.setProperty("--fs-vault-hole", `${portalRadiusPx.toFixed(1)}px`);
      }

      if (portalFlashRef.current) {
        const flashCurve =
          elapsed < 920
            ? 0
            : elapsed < 1260
            ? easeOutCubic((elapsed - 920) / 340)
            : 1 - easeOutCubic((elapsed - 1260) / 360);
        portalFlashRef.current.style.opacity = String(clamp01(flashCurve) * 0.85);
        portalFlashRef.current.style.transform = `scale(${Math.max(0.4, portalRadiusPx / 88).toFixed(3)})`;
      }

      if (chamberPlateRef.current) {
        chamberPlateRef.current.style.opacity = String(clamp01(pChamberOpen));
      }

      if (chamberGlowRef.current) {
        chamberGlowRef.current.style.opacity = String(clamp01(pChamberOpen));
      }

      if (vaultStageRef.current) {
        const stageOpacity = pAppear * pFadeOut;
        vaultStageRef.current.style.opacity = String(clamp01(stageOpacity));
        vaultStageRef.current.style.transform = `scale(${zoomScale.toFixed(4)})`;
      }

      if (progress < 1) {
        rafId = window.requestAnimationFrame(tick);
      } else {
        finish();
      }
    };

    rafId = window.requestAnimationFrame(tick);

    return () => {
      window.clearTimeout(interactiveTimer);
      window.clearTimeout(safetyTimer);
      if (rafId) window.cancelAnimationFrame(rafId);
    };
  }, []);

  // Hollow metallic ring bezel: transparent inside 53% so the portal opens straight through the center
  const outerBezelBg = isLight
    ? "radial-gradient(circle, transparent 0%, transparent 52%, rgba(203, 213, 225, 0.92) 54.5%, #e5ebf7 68%, #cbd5e1 88%, #94a3b8 100%)"
    : "radial-gradient(circle, transparent 0%, transparent 52%, rgba(15, 23, 42, 0.94) 54.5%, #121a30 68%, #070b15 88%, #03050b 100%)";

  return (
    <div
      data-testid="circular-vault-transition"
      role="status"
      aria-live="polite"
      aria-label="Unlocking FraudShield security vault"
      className={`fixed inset-0 w-screen h-screen z-[9990] flex items-center justify-center overflow-hidden select-none ${
        interactivePassThrough ? "pointer-events-none" : "pointer-events-auto"
      }`}
    >
      {/* Full-screen Aperture Backdrop with Circular Expanding Portal Mask */}
      <div
        ref={backdropRef}
        className={`absolute inset-0 ${reducedMotion ? "transition-opacity duration-200 opacity-0" : ""}`}
        style={{
          opacity: 0,
          background: isLight
            ? "radial-gradient(circle at 50% 50%, rgba(255,255,255,0.98) 0%, rgba(238,242,251,0.98) 48%, rgba(214,225,244,0.99) 100%)"
            : "radial-gradient(circle at 50% 50%, #0c1328 0%, #060913 54%, #02040a 100%)",
          WebkitMaskImage:
            "radial-gradient(circle at 50% 50%, transparent var(--fs-vault-hole, 0px), rgba(0,0,0,0.62) calc(var(--fs-vault-hole, 0px) + 18px), #000 calc(var(--fs-vault-hole, 0px) + 46px))",
          maskImage:
            "radial-gradient(circle at 50% 50%, transparent var(--fs-vault-hole, 0px), rgba(0,0,0,0.62) calc(var(--fs-vault-hole, 0px) + 18px), #000 calc(var(--fs-vault-hole, 0px) + 46px))",
          willChange: "opacity, mask-image",
        }}
      />

      {/* Ambient Blue/Purple Neon Ring Rim Glow during Aperture Expansion */}
      <div
        ref={portalFlashRef}
        className="absolute w-44 h-44 rounded-full pointer-events-none opacity-0"
        style={{
          background: isLight
            ? "radial-gradient(circle, transparent 42%, rgba(81,69,205,0.22) 62%, rgba(59,130,246,0.18) 76%, transparent 92%)"
            : "radial-gradient(circle, transparent 42%, rgba(167,139,250,0.34) 60%, rgba(56,189,248,0.26) 76%, transparent 92%)",
          boxShadow: isLight
            ? "0 0 65px rgba(81,69,205,0.32), inset 0 0 36px rgba(59,130,246,0.22)"
            : "0 0 85px rgba(124,58,237,0.52), inset 0 0 42px rgba(56,189,248,0.42)",
          willChange: "transform, opacity",
        }}
      />

      {/* Center Circular Mechanical Security Vault Assembly (dial exact-centered at 50vw, 50vh) */}
      {!reducedMotion && (
        <div
          ref={vaultStageRef}
          className="relative flex items-center justify-center"
          style={{ opacity: 0, transform: "scale(0.84)", willChange: "transform, opacity" }}
        >
          <div
            className="relative flex items-center justify-center rounded-full"
            style={{
              width: "clamp(245px, 56vmin, 400px)",
              height: "clamp(245px, 56vmin, 400px)",
              background: outerBezelBg,
              boxShadow: isLight
                ? "0 30px 90px -15px rgba(15, 23, 42, 0.28), 0 0 0 1px rgba(100, 116, 139, 0.35), inset 0 2px 12px rgba(255,255,255,0.85), inset 0 -8px 24px rgba(100,116,139,0.22)"
                : "0 35px 110px -10px rgba(0, 0, 0, 0.92), 0 0 70px rgba(99, 102, 241, 0.24), 0 0 0 1px rgba(148, 163, 184, 0.16), inset 0 2px 10px rgba(255,255,255,0.08), inset 0 -10px 28px rgba(0,0,0,0.85)",
            }}
          >
            <svg
              viewBox="0 0 420 420"
              className="w-full h-full overflow-visible"
              aria-hidden="true"
            >
              <defs>
                <linearGradient id="fs-vault-neon-arc" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor={isLight ? "#2563eb" : "#38bdf8"} />
                  <stop offset="50%" stopColor={isLight ? "#5145cd" : "#8b5cf6"} />
                  <stop offset="100%" stopColor={isLight ? "#6d28d9" : "#a78bfa"} stopOpacity="0.18" />
                </linearGradient>

                <linearGradient id="fs-vault-metal-ring" x1="15%" y1="10%" x2="85%" y2="90%">
                  <stop offset="0%" stopColor={isLight ? "#f8fafc" : "#334155"} />
                  <stop offset="50%" stopColor={isLight ? "#cbd5e1" : "#151d32"} />
                  <stop offset="100%" stopColor={isLight ? "#94a3b8" : "#070b15"} />
                </linearGradient>

                <linearGradient id="fs-vault-shield-grad" x1="0%" y1="0%" x2="100%" y2="100%">
                  <stop offset="0%" stopColor={isLight ? "#2563eb" : "#38bdf8"} />
                  <stop offset="100%" stopColor={isLight ? "#5145cd" : "#a78bfa"} />
                </linearGradient>

                <radialGradient id="fs-vault-core-glow" cx="50%" cy="50%" r="50%">
                  <stop offset="0%" stopColor={isLight ? "#6366f1" : "#38bdf8"} stopOpacity="0.45" />
                  <stop offset="55%" stopColor={isLight ? "#5145cd" : "#7c3aed"} stopOpacity="0.16" />
                  <stop offset="100%" stopColor="transparent" stopOpacity="0" />
                </radialGradient>
              </defs>

              {/* Outer Recessed Steel Bezel */}
              <circle
                cx="210"
                cy="210"
                r="198"
                fill="none"
                stroke="url(#fs-vault-metal-ring)"
                strokeWidth="10"
              />
              <circle
                cx="210"
                cy="210"
                r="188"
                fill="none"
                stroke={isLight ? "rgba(71, 85, 105, 0.26)" : "rgba(148, 163, 184, 0.16)"}
                strokeWidth="1.5"
              />

              {/* Outer Machined Gear Ring (CW GPU Keyframe Rotation) */}
              <g className="fs-vault-ring-cw">
                <circle
                  cx="210"
                  cy="210"
                  r="176"
                  fill="none"
                  stroke={isLight ? "rgba(51, 65, 85, 0.28)" : "rgba(100, 116, 139, 0.28)"}
                  strokeWidth="8"
                  strokeDasharray="18 10 6 10"
                />
                {outerNotches.map((deg) => (
                  <rect
                    key={deg}
                    x="208.5"
                    y="24"
                    width="3"
                    height="9"
                    rx="1"
                    fill={isLight ? "#475569" : "#64748b"}
                    opacity={deg % 90 === 0 ? 0.92 : 0.5}
                    transform={`rotate(${deg} 210 210)`}
                  />
                ))}
              </g>

              {/* Sweeping Blue + Purple Neon Energy Arcs */}
              <g className="fs-vault-arc-sweep">
                <circle
                  cx="210"
                  cy="210"
                  r="167"
                  fill="none"
                  stroke="url(#fs-vault-neon-arc)"
                  strokeWidth="2.8"
                  strokeLinecap="round"
                  strokeDasharray="120 140 70 160"
                />
                <circle
                  cx="210"
                  cy="210"
                  r="128"
                  fill="none"
                  stroke={isLight ? "#4f46e5" : "#38bdf8"}
                  strokeWidth="2.2"
                  strokeLinecap="round"
                  strokeDasharray="65 135 45 140"
                  opacity="0.88"
                />
              </g>

              {/* Precision Calibrated 60-Tick Vault Dial Ring (CCW GPU Keyframe Rotation) */}
              <g className="fs-vault-dial-ccw">
                <circle
                  cx="210"
                  cy="210"
                  r="148"
                  fill="none"
                  stroke={isLight ? "rgba(30, 41, 59, 0.14)" : "rgba(15, 23, 42, 0.85)"}
                  strokeWidth="20"
                />
                {ticks.map((tk) => (
                  <line
                    key={tk.idx}
                    x1={tk.x1}
                    y1={tk.y1}
                    x2={tk.x2}
                    y2={tk.y2}
                    stroke={
                      tk.cardinal
                        ? isLight
                          ? "#4f46e5"
                          : "#60a5fa"
                        : tk.major
                        ? isLight
                          ? "#334155"
                          : "#94a3b8"
                        : isLight
                        ? "#64748b"
                        : "#475569"
                    }
                    strokeWidth={tk.cardinal ? 2.4 : tk.major ? 1.5 : 0.9}
                    opacity={tk.cardinal ? 0.95 : tk.major ? 0.78 : 0.48}
                  />
                ))}
              </g>

              {/* Inner Chamber Door Plate (opens transparently right as Phase 3 iris opens) */}
              <circle
                ref={chamberPlateRef}
                cx="210"
                cy="210"
                r="116"
                fill={isLight ? "#eef2fb" : "#070b16"}
                stroke={isLight ? "rgba(79, 70, 229, 0.32)" : "rgba(139, 92, 246, 0.38)"}
                strokeWidth="2"
              />
              <circle
                ref={chamberGlowRef}
                cx="210"
                cy="210"
                r="108"
                fill="url(#fs-vault-core-glow)"
              />

              {/* Permanent Glowing Portal Frame Border (Stays Crisp During Zoom) */}
              <circle
                cx="210"
                cy="210"
                r="116"
                fill="none"
                stroke="url(#fs-vault-neon-arc)"
                strokeWidth="2.4"
                opacity="0.72"
              />

              {/* 6 Mechanical Locking Iris Arms / Spokes (Outer radial angle separated cleanly from CSS retract) */}
              {irisAngles.map((deg) => (
                <g key={deg} transform={`rotate(${deg} 210 210)`}>
                  <g className="fs-vault-iris-retract">
                    <path
                      d="M 202 102 L 218 102 L 213.5 158 L 206.5 158 Z"
                      fill="url(#fs-vault-metal-ring)"
                      stroke={isLight ? "rgba(51, 65, 85, 0.55)" : "rgba(148, 163, 184, 0.32)"}
                      strokeWidth="1.2"
                    />
                    <line
                      x1="210"
                      y1="114"
                      x2="210"
                      y2="148"
                      stroke={isLight ? "#4f46e5" : "#38bdf8"}
                      strokeWidth="1.8"
                      strokeLinecap="round"
                      opacity="0.88"
                    />
                    <circle
                      cx="210"
                      cy="108"
                      r="2"
                      fill={isLight ? "#64748b" : "#94a3b8"}
                      opacity="0.8"
                    />
                  </g>
                </g>
              ))}

              {/* Phase 1 Center Ignition Beacon Point */}
              <g className="fs-vault-beacon">
                <circle
                  cx="210"
                  cy="210"
                  r="9"
                  fill={isLight ? "#4f46e5" : "#38bdf8"}
                  opacity="0.9"
                />
                <circle
                  cx="210"
                  cy="210"
                  r="20"
                  fill="none"
                  stroke={isLight ? "#6366f1" : "#a78bfa"}
                  strokeWidth="1.6"
                  opacity="0.55"
                />
              </g>

              {/* Central Glowing FraudShield Shield Hub */}
              <g className="fs-vault-core-hub">
                <circle
                  cx="210"
                  cy="210"
                  r="52"
                  fill={isLight ? "#ffffff" : "#0b1123"}
                  stroke="url(#fs-vault-shield-grad)"
                  strokeWidth="2.8"
                />
                <circle
                  cx="210"
                  cy="210"
                  r="44"
                  fill="none"
                  stroke={isLight ? "rgba(81, 69, 205, 0.28)" : "rgba(56, 189, 248, 0.38)"}
                  strokeDasharray="4 4"
                  strokeWidth="1.2"
                />
                {/* Crisp Geometric FraudShield Shield Mark */}
                <path
                  d="M210 175 L232 184.5 V203 C232 218.5 222.4 231.5 210 237 C197.6 231.5 188 218.5 188 203 V184.5 Z"
                  fill={isLight ? "rgba(79, 70, 229, 0.14)" : "rgba(56, 189, 248, 0.18)"}
                  stroke="url(#fs-vault-shield-grad)"
                  strokeWidth="2.5"
                  strokeLinejoin="round"
                />
                {/* Verified Core Pulse Check */}
                <path
                  d="M201 206 L207.5 212.5 L220 198.5"
                  fill="none"
                  stroke={isLight ? "#4338ca" : "#38bdf8"}
                  strokeWidth="2.8"
                  strokeLinecap="round"
                  strokeLinejoin="round"
                />
                {/* 3 Telemetry Indicator Dots */}
                <circle cx="198" cy="247" r="2.3" fill={isLight ? "#64748b" : "#94a3b8"} />
                <circle cx="210" cy="247" r="2.7" fill={isLight ? "#4f46e5" : "#38bdf8"} />
                <circle cx="222" cy="247" r="2.3" fill={isLight ? "#7c3aed" : "#a78bfa"} />
              </g>
            </svg>

            {/* Subtle FraudShield Branding Anchored Cleanly Below Exact-Centered Dial */}
            <div className="absolute top-full left-1/2 -translate-x-1/2 pt-5 w-max max-w-[92vw]">
              <div className="fs-vault-branding text-center space-y-1.5 px-4">
                <div
                  className={`inline-flex items-center gap-2 text-[10.5px] font-mono uppercase tracking-[0.22em] ${
                    isLight ? "text-indigo-700 font-semibold" : "text-sky-300/95"
                  }`}
                >
                  <span
                    className={`w-1.5 h-1.5 rounded-full ${
                      isLight
                        ? "bg-indigo-600 shadow-[0_0_8px_rgba(79,70,229,0.7)]"
                        : "bg-sky-400 shadow-[0_0_8px_#38bdf8]"
                    }`}
                  />
                  <span>FraudShield AI · Vault Unlocked</span>
                </div>

                <h2
                  className={`text-xl sm:text-2xl font-semibold tracking-tight ${
                    isLight ? "text-slate-900" : "text-white"
                  }`}
                >
                  Welcome back, {firstName}
                </h2>

                <p
                  className={`text-xs tracking-wide ${
                    isLight ? "text-slate-600" : "text-slate-400"
                  }`}
                >
                  Predict. Explain. Prevent. Protect.
                </p>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
