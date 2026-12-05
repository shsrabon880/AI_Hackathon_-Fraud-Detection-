import React, { useEffect, useMemo, useRef, useState } from "react";
import { Check, ChevronDown, Globe, Search, Sparkles, X } from "lucide-react";
import { DirectoryCountry } from "../types/connectors";

interface CountrySelectorProps {
  countries: DirectoryCountry[];
  selectedCode: string;
  onSelect: (countryCode: string) => void;
  lang: string;
}

export const CountrySelector: React.FC<CountrySelectorProps> = ({
  countries,
  selectedCode,
  onSelect,
  lang,
}) => {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const rootRef = useRef<HTMLDivElement | null>(null);
  const searchInputRef = useRef<HTMLInputElement | null>(null);

  const selected = useMemo(
    () => countries.find((c) => c.country_code === selectedCode) || countries[0] || null,
    [countries, selectedCode]
  );

  useEffect(() => {
    const onDocClick = (e: MouseEvent) => {
      if (rootRef.current && !rootRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    document.addEventListener("mousedown", onDocClick);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onDocClick);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, []);

  useEffect(() => {
    if (open) {
      window.setTimeout(() => searchInputRef.current?.focus(), 40);
    } else {
      setQuery("");
    }
  }, [open]);

  const filtered = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return countries;
    return countries.filter((c) => {
      const hay = [
        c.country_code,
        c.official_name,
        c.display_name,
        c.regulator_name,
        ...Object.values(c.localized_names || {}),
      ]
        .join(" ")
        .toLowerCase();
      return hay.includes(q);
    });
  }, [countries, query]);

  const priorityCountries = useMemo(
    () => filtered.filter((c) => c.is_language_priority),
    [filtered]
  );
  const otherCountries = useMemo(
    () => filtered.filter((c) => !c.is_language_priority),
    [filtered]
  );

  const renderOption = (c: DirectoryCountry) => {
    const isActive = c.country_code === selectedCode;
    return (
      <button
        key={c.country_code}
        type="button"
        onClick={() => {
          onSelect(c.country_code);
          setOpen(false);
        }}
        className={`w-full px-3 py-2 flex items-center justify-between gap-2 text-start text-xs rounded-lg transition-colors ${
          isActive
            ? "bg-[#2e2259] text-white border border-purple-500/50"
            : "text-slate-200 hover:bg-[#141c33] border border-transparent"
        }`}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          <span
            className="w-7 h-7 rounded-md bg-[#161f38] border border-[#2a3960] flex items-center justify-center text-[10px] font-mono font-bold text-sky-300 shrink-0"
            aria-hidden="true"
          >
            {c.country_code}
          </span>
          <div className="min-w-0">
            <div className="font-semibold truncate">{c.display_name}</div>
            <div className="text-[10.5px] text-slate-400 truncate">
              {c.total_institutions} banks · {c.supported_institutions} connectable
            </div>
          </div>
        </div>
        {isActive && <Check className="w-4 h-4 text-emerald-400 shrink-0" />}
      </button>
    );
  };

  return (
    <div ref={rootRef} className="relative w-full md:w-[300px] shrink-0">
      <button
        type="button"
        onClick={() => setOpen((v) => !v)}
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-label="Select Country for Banking Directory"
        data-testid="country-selector-trigger"
        className="w-full px-3 py-2.5 rounded-xl bg-[#0d1322] hover:bg-[#121a30] border border-[#263457] hover:border-purple-500/60 flex items-center justify-between gap-3 text-start transition-colors shadow-sm"
      >
        <div className="flex items-center gap-2.5 min-w-0">
          {selected ? (
            <>
              <span
                className="w-9 h-9 rounded-lg bg-[#161f38] border border-[#2a3960] flex items-center justify-center text-xs font-mono font-bold text-sky-300 shrink-0"
                aria-hidden="true"
              >
                {selected.country_code}
              </span>
              <div className="min-w-0">
                <div className="text-[10px] uppercase tracking-wider text-slate-400 font-medium flex items-center gap-1">
                  <Globe className="w-3 h-3 text-purple-300" />
                  <span>Country</span>
                </div>
                <div className="text-sm font-bold text-white truncate">
                  {selected.display_name}
                </div>
              </div>
            </>
          ) : (
            <span className="text-xs text-slate-400">Loading countries...</span>
          )}
        </div>
        <ChevronDown className={`w-4 h-4 text-slate-400 shrink-0 transition-transform ${open ? "rotate-180" : ""}`} />
      </button>

      {open && (
        <div
          role="listbox"
          className="absolute z-40 mt-2 inset-x-0 bg-[#0b1020] border border-[#2a385e] rounded-xl shadow-2xl overflow-hidden"
        >
          <div className="p-2.5 border-b border-[#1b2644] bg-[#080c18]">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-slate-500 absolute start-3 top-2.5" />
              <input
                ref={searchInputRef}
                type="text"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search country or code..."
                aria-label="Search country"
                className="w-full ps-8 pe-7 py-1.5 rounded-lg bg-[#0d1322] border border-[#1f2c4a] text-xs text-white focus:outline-none focus:border-purple-500"
              />
              {query && (
                <button
                  type="button"
                  onClick={() => setQuery("")}
                  aria-label="Clear country search"
                  className="absolute end-2 top-2 text-slate-400 hover:text-white"
                >
                  <X className="w-3.5 h-3.5" />
                </button>
              )}
            </div>
          </div>

          <div className="max-h-80 overflow-y-auto p-2 space-y-2">
            {priorityCountries.length > 0 && (
              <div className="space-y-1">
                <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-purple-300 flex items-center gap-1.5">
                  <Sparkles className="w-3 h-3" />
                  <span>Recommended ({lang.toUpperCase()})</span>
                </div>
                {priorityCountries.map(renderOption)}
              </div>
            )}

            {otherCountries.length > 0 && (
              <div className="space-y-1">
                <div className="px-2 py-1 text-[10px] font-bold uppercase tracking-wider text-slate-400">
                  {priorityCountries.length > 0 ? "Other Countries" : "All Countries"}
                </div>
                {otherCountries.map(renderOption)}
              </div>
            )}

            {filtered.length === 0 && (
              <div className="py-6 text-center text-xs text-slate-400">
                No matching countries found.
              </div>
            )}
          </div>
        </div>
      )}
    </div>
  );
};
