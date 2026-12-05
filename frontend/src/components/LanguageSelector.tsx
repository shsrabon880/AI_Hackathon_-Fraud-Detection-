import React from "react";
import { Globe } from "lucide-react";
import { LangCode, SUPPORTED_LANGUAGES } from "../i18n/translations";
import { useLanguage } from "../context/LanguageContext";
import { useTheme } from "../context/ThemeContext";

export const LanguageSelector: React.FC<{ compact?: boolean }> = ({ compact = false }) => {
  const { lang, setLanguage } = useLanguage();
  const { isDark } = useTheme();

  return (
    <div
      className={`inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg border text-xs transition-colors ${
        isDark
          ? "bg-[#0d1322] border-[#1d2842] text-slate-200"
          : "bg-white border-[#CBD5E1] text-[#172033] shadow-sm"
      }`}
    >
      <Globe className={`w-3.5 h-3.5 shrink-0 ${isDark ? "text-[#a78bfa]" : "text-[#5145CD]"}`} />
      <select
        aria-label="Select Language"
        value={lang}
        onChange={(e) => setLanguage(e.target.value as LangCode)}
        className={`bg-transparent text-xs focus:outline-none cursor-pointer ${
          isDark ? "text-slate-100" : "text-[#172033]"
        }`}
      >
        {SUPPORTED_LANGUAGES.map((l) => (
          <option
            key={l.code}
            value={l.code}
            className={isDark ? "bg-[#0d1322] text-white" : "bg-white text-[#172033]"}
          >
            {compact ? l.nativeLabel : `${l.nativeLabel} (${l.englishName})`}
          </option>
        ))}
      </select>
    </div>
  );
};
