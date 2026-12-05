import React, { useState } from "react";

const VERIFIED_LOCAL_LOGOS: Record<string, { src: string; bg: string; pad?: string }> = {
  city_bank: { src: "/logos/city_bank.webp", bg: "bg-[#080c17]", pad: "p-1" },
  dbbl: { src: "/logos/dbbl.jpg", bg: "bg-white", pad: "p-1" },
  dhaka_bank: { src: "/logos/dhaka_bank.png", bg: "bg-[#f3f4f6]", pad: "p-1" },
  islami_bank: { src: "/logos/islami_bank.jpg", bg: "bg-white", pad: "p-1" },
  trust_bank: { src: "/logos/trust_bank.png", bg: "bg-white", pad: "p-1" },
  ebl: { src: "/logos/ebl.png", bg: "bg-white", pad: "p-1" },
  brac_bank: { src: "/logos/brac_bank.jpg", bg: "bg-[#004b93]", pad: "p-0.5" },
  bank_asia: { src: "/logos/bank_asia.png", bg: "bg-[#0161ad]", pad: "p-1" },
  prime_bank: { src: "/logos/prime_bank.png", bg: "bg-[#eceef1]", pad: "p-1" },
  scb_bd: { src: "/logos/scb_bd.png", bg: "bg-white", pad: "p-1.5" },
  bkash: { src: "/logos/bkash.jpg", bg: "bg-white", pad: "p-1" },
  nagad: { src: "/logos/nagad.png", bg: "bg-white", pad: "p-1" },
  rocket: { src: "/logos/rocket.webp", bg: "bg-[#0b0e1a]", pad: "p-1" },
  upay: { src: "/logos/upay.png", bg: "bg-white", pad: "p-1" },
};

function computeInitials(name: string): string {
  const words = (name || "")
    .replace(/[^A-Za-z0-9\s]/g, " ")
    .split(/\s+/)
    .filter((w) => w.length > 0 && !["of", "the", "and", "limited", "plc", "bank"].includes(w.toLowerCase()));
  if (words.length >= 2) {
    return (words[0][0] + words[1][0]).toUpperCase();
  }
  return (name || "BK").replace(/\s+/g, "").slice(0, 2).toUpperCase();
}

export const InstitutionLogo: React.FC<{
  code?: string | null;
  logoSource?: string | null;
  logoVerified?: boolean;
  name: string;
  size?: "md" | "lg";
}> = ({ code, logoSource, logoVerified, name, size = "md" }) => {
  const [imgFailed, setImgFailed] = useState(false);
  const localMatch = code ? VERIFIED_LOCAL_LOGOS[code] : undefined;
  const resolvedSrc = logoVerified && logoSource ? logoSource : localMatch?.src;
  const boxDim = size === "lg" ? "w-14 h-14" : "w-12 h-12";
  const isTransparentAutoThemeSvg = resolvedSrc?.includes("fr_boursobank.svg");
  const containerBg = localMatch?.bg || (isTransparentAutoThemeSvg ? "bg-slate-200" : "bg-white");

  if (resolvedSrc && !imgFailed) {
    return (
      <div
        className={`${boxDim} rounded-xl overflow-hidden flex items-center justify-center border border-white/15 shadow-sm shrink-0 ${
          localMatch?.pad || "p-1.5"
        } ${containerBg}`}
        title={`${name} (Verified Brand Logo)`}
      >
        <img
          src={resolvedSrc}
          alt={`${name} official logo`}
          onError={() => setImgFailed(true)}
          className="w-full h-full object-contain"
        />
      </div>
    );
  }

  return (
    <div
      className={`${boxDim} rounded-xl flex items-center justify-center font-bold text-sm tracking-tight shadow-inner border border-indigo-400/25 shrink-0 bg-gradient-to-br from-[#161e38] to-[#0f1529] text-indigo-200`}
      aria-label={`${name} initials emblem`}
      title={`${name} — Initials Fallback (No unverified logo displayed)`}
    >
      <span>{computeInitials(name)}</span>
    </div>
  );
};
