import React, { useEffect, useState } from "react";
import { API_BASE } from "../services/api";

export type AvatarSize = "xs" | "sm" | "md" | "lg" | "xl";

const SIZE_CLASSES: Record<AvatarSize, string> = {
  xs: "w-7 h-7 text-[10px]",
  sm: "w-8 h-8 text-[11px]",
  md: "w-10 h-10 text-xs",
  lg: "w-14 h-14 text-base",
  xl: "w-24 h-24 text-2xl",
};

export function resolveAvatarUrl(avatarUrl?: string | null): string | null {
  if (!avatarUrl || !avatarUrl.trim()) return null;
  if (/^https?:\/\//i.test(avatarUrl) || avatarUrl.startsWith("data:") || avatarUrl.startsWith("blob:")) {
    return avatarUrl;
  }
  return `${API_BASE}${avatarUrl.startsWith("/") ? "" : "/"}${avatarUrl}`;
}

export function computeInitials(fullName?: string | null, email?: string | null): string {
  const cleanName = (fullName || "").trim();
  if (cleanName) {
    const parts = cleanName.split(/\s+/).filter(Boolean);
    if (parts.length >= 2) {
      return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase();
    }
    return cleanName.slice(0, 2).toUpperCase();
  }
  const cleanEmail = (email || "").trim();
  if (cleanEmail) {
    return cleanEmail.slice(0, 2).toUpperCase();
  }
  return "FS";
}

interface UserAvatarProps {
  fullName?: string | null;
  email?: string | null;
  avatarUrl?: string | null;
  size?: AvatarSize;
  className?: string;
  alt?: string;
}

export const UserAvatar: React.FC<UserAvatarProps> = ({
  fullName,
  email,
  avatarUrl,
  size = "sm",
  className = "",
  alt,
}) => {
  const resolvedSrc = resolveAvatarUrl(avatarUrl);
  const [failedSrc, setFailedSrc] = useState<string | null>(null);

  useEffect(() => {
    if (resolvedSrc !== failedSrc) {
      setFailedSrc(null);
    }
  }, [resolvedSrc]);

  const initials = computeInitials(fullName, email);
  const sizeClass = SIZE_CLASSES[size];
  const label = alt || fullName || email || "User avatar";

  if (resolvedSrc && failedSrc !== resolvedSrc) {
    return (
      <img
        src={resolvedSrc}
        alt={label}
        onError={() => setFailedSrc(resolvedSrc)}
        className={`${sizeClass} rounded-full object-cover shrink-0 border border-purple-400/45 bg-[#0b1020] shadow-[0_0_12px_rgba(167,139,250,0.18)] ${className}`}
      />
    );
  }

  return (
    <div
      role="img"
      aria-label={label}
      className={`fs-keep-white ${sizeClass} rounded-full shrink-0 flex items-center justify-center font-bold tracking-tight text-white select-none bg-gradient-to-br from-[#2e2259] via-[#1c2345] to-[#3b152a] border border-purple-400/40 shadow-[0_0_12px_rgba(167,139,250,0.16)] ${className}`}
    >
      {initials}
    </div>
  );
};
