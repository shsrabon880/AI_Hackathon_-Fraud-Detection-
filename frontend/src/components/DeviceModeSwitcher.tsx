import React, { useRef } from "react";
import { Monitor, Smartphone } from "lucide-react";
import { DeviceMode, useDeviceMode } from "../context/DeviceModeContext";
import { useTheme } from "../context/ThemeContext";

interface DeviceModeSwitcherProps {
  compact?: boolean;
}

export const DeviceModeSwitcher: React.FC<DeviceModeSwitcherProps> = ({ compact = false }) => {
  const { deviceMode, setDeviceMode } = useDeviceMode();
  const { isDark } = useTheme();
  const phoneBtnRef = useRef<HTMLButtonElement | null>(null);
  const desktopBtnRef = useRef<HTMLButtonElement | null>(null);

  const handleKeyDown = (current: DeviceMode, e: React.KeyboardEvent<HTMLButtonElement>) => {
    if (e.key === "ArrowRight" || e.key === "ArrowLeft") {
      e.preventDefault();
      const next: DeviceMode = current === "phone" ? "desktop" : "phone";
      setDeviceMode(next);
      if (next === "phone") {
        phoneBtnRef.current?.focus();
      } else {
        desktopBtnRef.current?.focus();
      }
    }
  };

  const containerCls = isDark
    ? "bg-[#0d1324] border-[#253152]"
    : "bg-slate-100 border-slate-300 shadow-sm";

  const activeCls = isDark
    ? "bg-gradient-to-r from-[#4c3599] to-[#3b82f6]/85 text-white border border-purple-400/50 shadow-[0_0_12px_rgba(124,58,237,0.35)]"
    : "bg-indigo-600 text-white border border-indigo-500 shadow-sm";

  const inactiveCls = isDark
    ? "text-slate-300 hover:text-white hover:bg-[#16203a] border border-transparent"
    : "text-slate-600 hover:text-slate-900 hover:bg-white border border-transparent";

  return (
    <div
      role="group"
      aria-label="Website display mode switcher"
      className={`fs-device-switcher inline-flex items-center p-0.5 rounded-lg border transition-colors motion-reduce:transition-none ${containerCls}`}
    >
      <button
        ref={phoneBtnRef}
        type="button"
        onClick={() => setDeviceMode("phone")}
        onKeyDown={(e) => handleKeyDown("phone", e)}
        aria-label="Switch to Phone Mode"
        aria-pressed={deviceMode === "phone"}
        title="Phone Mode (Mobile preview layout)"
        data-testid="device-mode-phone"
        className={`inline-flex items-center justify-center gap-1 rounded-md font-semibold whitespace-nowrap transition-all duration-150 motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-purple-400 ${
          compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1 text-[11.5px] gap-1.5"
        } ${deviceMode === "phone" ? activeCls : inactiveCls}`}
      >
        <Smartphone className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
        <span>Phone</span>
      </button>

      <button
        ref={desktopBtnRef}
        type="button"
        onClick={() => setDeviceMode("desktop")}
        onKeyDown={(e) => handleKeyDown("desktop", e)}
        aria-label="Switch to PC or Laptop Mode"
        aria-pressed={deviceMode === "desktop"}
        title="PC / Laptop Mode (Desktop layout)"
        data-testid="device-mode-desktop"
        className={`inline-flex items-center justify-center gap-1 rounded-md font-semibold whitespace-nowrap transition-all duration-150 motion-reduce:transition-none focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-sky-400 ${
          compact ? "px-2 py-1 text-[11px]" : "px-2.5 py-1 text-[11.5px] gap-1.5"
        } ${deviceMode === "desktop" ? activeCls : inactiveCls}`}
      >
        <Monitor className="w-3.5 h-3.5 shrink-0" aria-hidden="true" />
        <span>{compact ? "PC" : "PC / Laptop"}</span>
      </button>
    </div>
  );
};
