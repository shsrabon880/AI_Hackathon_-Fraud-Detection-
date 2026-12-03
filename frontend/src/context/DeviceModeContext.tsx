import React, { createContext, useCallback, useContext, useEffect, useState } from "react";

export type DeviceMode = "phone" | "desktop";

const STORAGE_KEY = "fs_device_mode";

interface DeviceModeContextValue {
  deviceMode: DeviceMode;
  isPhoneMode: boolean;
  isDesktopMode: boolean;
  setDeviceMode: (mode: DeviceMode) => void;
  toggleDeviceMode: () => void;
}

const DeviceModeContext = createContext<DeviceModeContextValue | null>(null);

function hasSavedPreference(): DeviceMode | null {
  try {
    const saved = localStorage.getItem(STORAGE_KEY);
    if (saved === "phone" || saved === "desktop") {
      return saved;
    }
  } catch {
    // Ignore storage access errors in restricted privacy contexts
  }
  return null;
}

function resolveInitialDeviceMode(): DeviceMode {
  const saved = hasSavedPreference();
  if (saved) return saved;
  if (typeof window !== "undefined" && window.innerWidth < 768) {
    return "phone";
  }
  return "desktop";
}

export const DeviceModeProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [deviceMode, setDeviceModeState] = useState<DeviceMode>(resolveInitialDeviceMode);

  useEffect(() => {
    const root = document.documentElement;
    root.dataset.deviceMode = deviceMode;
    root.classList.toggle("fs-mode-phone", deviceMode === "phone");
    root.classList.toggle("fs-mode-desktop", deviceMode === "desktop");
  }, [deviceMode]);

  // If the user has not saved an explicit manual preference, follow viewport crossing 768px naturally
  useEffect(() => {
    const onResize = () => {
      if (hasSavedPreference()) return;
      const next: DeviceMode = window.innerWidth < 768 ? "phone" : "desktop";
      setDeviceModeState((prev) => (prev === next ? prev : next));
    };
    window.addEventListener("resize", onResize, { passive: true });
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const setDeviceMode = useCallback((mode: DeviceMode) => {
    setDeviceModeState(mode);
    try {
      localStorage.setItem(STORAGE_KEY, mode);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  const toggleDeviceMode = useCallback(() => {
    setDeviceModeState((prev) => {
      const next: DeviceMode = prev === "phone" ? "desktop" : "phone";
      try {
        localStorage.setItem(STORAGE_KEY, next);
      } catch {
        // Ignore storage access errors
      }
      return next;
    });
  }, []);

  return (
    <DeviceModeContext.Provider
      value={{
        deviceMode,
        isPhoneMode: deviceMode === "phone",
        isDesktopMode: deviceMode === "desktop",
        setDeviceMode,
        toggleDeviceMode,
      }}
    >
      {children}
    </DeviceModeContext.Provider>
  );
};

export function useDeviceMode(): DeviceModeContextValue {
  const ctx = useContext(DeviceModeContext);
  if (!ctx) {
    throw new Error("useDeviceMode must be used within DeviceModeProvider");
  }
  return ctx;
}
