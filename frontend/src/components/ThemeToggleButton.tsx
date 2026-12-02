import React from "react";
import { Moon, Sun } from "lucide-react";
import { useTheme } from "../context/ThemeContext";

export const ThemeToggleButton: React.FC = () => {
  const { isDark, toggleTheme } = useTheme();

  return (
    <button
      type="button"
      onClick={toggleTheme}
      aria-label={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
      title={isDark ? "Switch to Light Mode" : "Switch to Dark Mode"}
      className={`p-2 rounded-lg border transition-colors flex items-center justify-center ${
        isDark
          ? "bg-[#101729] border-[#253152] text-amber-300 hover:text-amber-200 hover:border-purple-500/50"
          : "bg-white border-slate-300 text-indigo-700 hover:text-indigo-900 hover:border-indigo-400 shadow-sm"
      }`}
    >
      {isDark ? <Sun className="w-4 h-4" /> : <Moon className="w-4 h-4" />}
    </button>
  );
};
