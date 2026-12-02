export const CRITICAL_RISK_THRESHOLD = 80;

export type RiskCategory = "Normal / Review Risk" | "Critical Risk";

export function isCriticalRisk(score: number): boolean {
  return Number(score) >= CRITICAL_RISK_THRESHOLD;
}

export function classifyRiskCategory(score: number): RiskCategory {
  return isCriticalRisk(score) ? "Critical Risk" : "Normal / Review Risk";
}

export function getRiskBadgeStyle(score: number): string {
  return isCriticalRisk(score)
    ? "bg-red-500/15 text-red-400 border border-red-500/35"
    : "bg-indigo-500/15 text-indigo-300 border border-indigo-400/35";
}

export function getRiskTextColor(score: number): string {
  return isCriticalRisk(score) ? "text-red-400" : "text-indigo-300";
}
