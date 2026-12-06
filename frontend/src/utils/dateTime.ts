/**
 * Centralized UTC-safe date parsing and real-time local formatting helpers.
 * Ensures naive ISO timestamps (without trailing 'Z' or offset) are always
 * treated as UTC rather than misread as local browser time.
 */

const HAS_TZ_RE = /(?:Z|[+-]\d{2}:?\d{2})$/i;
const NAIVE_ISO_RE = /^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/;

export function parseServerDate(value: string | Date | null | undefined): Date | null {
  if (!value) return null;
  if (value instanceof Date) {
    return Number.isNaN(value.getTime()) ? null : value;
  }
  const trimmed = String(value).trim();
  if (!trimmed) return null;

  let normalized = trimmed;
  if (NAIVE_ISO_RE.test(trimmed) && !HAS_TZ_RE.test(trimmed)) {
    normalized = `${trimmed.replace(" ", "T")}Z`;
  }
  const dt = new Date(normalized);
  return Number.isNaN(dt.getTime()) ? null : dt;
}

export function formatLocalDateTime(
  value: string | Date | null | undefined,
  locale?: string,
  includeSeconds = false
): string {
  const dt = parseServerDate(value);
  if (!dt) return "Not Available";
  try {
    return new Intl.DateTimeFormat(locale || undefined, {
      dateStyle: "medium",
      timeStyle: includeSeconds ? "medium" : "short",
    }).format(dt);
  } catch {
    return dt.toLocaleString();
  }
}

export function formatLocalDate(value: string | Date | null | undefined, locale?: string): string {
  const dt = parseServerDate(value);
  if (!dt) return "Not Available";
  try {
    return new Intl.DateTimeFormat(locale || undefined, {
      year: "numeric",
      month: "short",
      day: "2-digit",
    }).format(dt);
  } catch {
    return dt.toLocaleDateString();
  }
}

export function formatLocalTime(
  value: string | Date | null | undefined,
  locale?: string,
  includeSeconds = true
): string {
  const dt = parseServerDate(value);
  if (!dt) return "Not Available";
  try {
    return new Intl.DateTimeFormat(locale || undefined, {
      hour: "2-digit",
      minute: "2-digit",
      ...(includeSeconds ? { second: "2-digit" } : {}),
    }).format(dt);
  } catch {
    return dt.toLocaleTimeString();
  }
}

export function formatTimeInZone(
  date: Date,
  timeZone?: string | null,
  locale?: string
): string {
  try {
    return new Intl.DateTimeFormat(locale || "en-US", {
      timeZone: timeZone || undefined,
      year: "numeric",
      month: "short",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      second: "2-digit",
      timeZoneName: "short",
    }).format(date);
  } catch {
    return date.toLocaleString();
  }
}

export function getBrowserTimeZoneLabel(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "Local";
  } catch {
    return "Local";
  }
}
