import React, { Suspense, lazy, useEffect, useState } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { Clock } from "lucide-react";
import { DeviceModeSwitcher } from "./components/DeviceModeSwitcher";
import { CircularVaultTransition } from "./components/CircularVaultTransition";
import { FraudShieldAssistant } from "./components/FraudShieldAssistant";
import { LanguageSelector } from "./components/LanguageSelector";
import { NavbarProfileMenu } from "./components/NavbarProfileMenu";
import { NotificationCenter } from "./components/NotificationCenter";
import { Sidebar } from "./components/Sidebar";
import { ThemeToggleButton } from "./components/ThemeToggleButton";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { DeviceModeProvider, useDeviceMode } from "./context/DeviceModeContext";
import { LanguageProvider } from "./context/LanguageContext";
import { RiskDecisionProvider } from "./context/RiskDecisionContext";
import { ThemeProvider } from "./context/ThemeContext";
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { UserAgreementPage } from "./pages/UserAgreementPage";
import { formatLocalTime, getBrowserTimeZoneLabel } from "./utils/dateTime";

const LiveClockBadge: React.FC = () => {
  const [now, setNow] = useState<Date>(() => new Date());
  useEffect(() => {
    const iv = window.setInterval(() => setNow(new Date()), 1000);
    return () => window.clearInterval(iv);
  }, []);
  const tz = getBrowserTimeZoneLabel();
  return (
    <div
      title={`Live Local System Time (${tz})`}
      className="hidden xl:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-[#0d1322] border border-[#1d2842] text-[11px] font-mono text-slate-300"
    >
      <Clock className="w-3.5 h-3.5 text-emerald-400" />
      <span>{formatLocalTime(now)}</span>
      <span className="text-[10px] text-slate-500">{tz}</span>
    </div>
  );
};

// Route-based code splitting for secondary routes
const RecipientLookupSection = lazy(() =>
  import("./components/RecipientLookupSection").then((m) => ({
    default: m.RecipientLookupSection,
  }))
);
const ConnectorsPage = lazy(() =>
  import("./pages/ConnectorsPage").then((m) => ({ default: m.ConnectorsPage }))
);
const DevicesPage = lazy(() =>
  import("./pages/DevicesPage").then((m) => ({ default: m.DevicesPage }))
);
const SecurityPoliciesPage = lazy(() =>
  import("./pages/SecurityPoliciesPage").then((m) => ({ default: m.SecurityPoliciesPage }))
);
const ServicesPage = lazy(() =>
  import("./pages/ServicesPage").then((m) => ({ default: m.ServicesPage }))
);
const SessionsPage = lazy(() =>
  import("./pages/SessionsPage").then((m) => ({ default: m.SessionsPage }))
);
const SystemUsersPage = lazy(() =>
  import("./pages/SystemUsersPage").then((m) => ({ default: m.SystemUsersPage }))
);
const TransactionHistoryPage = lazy(() =>
  import("./pages/TransactionHistoryPage").then((m) => ({ default: m.TransactionHistoryPage }))
);
const IncidentReportsPage = lazy(() =>
  import("./pages/IncidentReportsPage").then((m) => ({ default: m.IncidentReportsPage }))
);
const ProfilePage = lazy(() =>
  import("./pages/ProfilePage").then((m) => ({ default: m.ProfilePage }))
);
const AlertsPage = lazy(() =>
  import("./pages/SecondaryPages").then((m) => ({ default: m.AlertsPage }))
);
const AnalyticsPage = lazy(() =>
  import("./pages/SecondaryPages").then((m) => ({ default: m.AnalyticsPage }))
);
const AuditLogsPage = lazy(() =>
  import("./pages/SecondaryPages").then((m) => ({ default: m.AuditLogsPage }))
);
const GraphNetworkPage = lazy(() =>
  import("./pages/SecondaryPages").then((m) => ({ default: m.GraphNetworkPage }))
);
const InvestigationPage = lazy(() =>
  import("./pages/SecondaryPages").then((m) => ({ default: m.InvestigationPage }))
);

const RouteFallback: React.FC = () => (
  <div className="space-y-4 animate-pulse">
    <div className="h-10 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
      <div className="lg:col-span-8 h-52 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
      <div className="lg:col-span-4 h-52 rounded-xl bg-[#0d1322] border border-[#1d2842]" />
    </div>
  </div>
);

const ProtectedShell: React.FC = () => {
  const { user, loading, justLoggedIn, clearJustLoggedIn } = useAuth();
  const { isPhoneMode } = useDeviceMode();

  if (loading) {
    return (
      <div className="min-h-screen bg-[#060913] flex items-center justify-center text-sm text-slate-400">
        Loading...
      </div>
    );
  }

  if (!user) {
    return <LoginPage />;
  }

  if (user.agreement_required) {
    return <UserAgreementPage />;
  }

  const firstName = (user.full_name || user.email || "User").trim().split(/\s+/)[0];

  return (
    <RiskDecisionProvider>
      <div
        className={`relative min-h-screen bg-[#060913] text-slate-100 transition-[max-width] duration-200 motion-reduce:transition-none ${
          isPhoneMode
            ? "w-full max-w-[430px] mx-auto flex flex-col overflow-x-hidden md:border-x md:border-[#231d42] md:shadow-[0_0_80px_rgba(124,58,237,0.16)]"
            : "flex min-w-[1024px] lg:min-w-0 w-full overflow-x-hidden"
        } ${justLoggedIn ? "fs-vault-entering" : ""}`}
      >
        {justLoggedIn && (
          <CircularVaultTransition
            userName={user.full_name || firstName}
            onComplete={clearJustLoggedIn}
          />
        )}
        <Sidebar />
        <div className="flex-1 min-w-0 flex flex-col">
          {/* Desktop Top Utility Bar: Device Mode Switcher + Theme + Language Selector + Real-Time Notification Center */}
          {!isPhoneMode && (
            <div className="relative z-30 flex h-12 px-6 border-b border-[#141b2e] bg-[#080c17]/75 items-center justify-between gap-3">
              <span className="fs-entry-welcome text-xs font-semibold text-slate-200 tracking-wide flex items-center gap-2">
                {justLoggedIn ? (
                  <>
                    <span className="w-2 h-2 rounded-full bg-emerald-400 shadow-[0_0_8px_#34d399]" />
                    <span>Welcome back, {firstName}</span>
                  </>
                ) : (
                  <span>FinSphere AI – FraudShield</span>
                )}
              </span>
              <div className="flex items-center gap-2.5 fs-focus-group">
                <LiveClockBadge />
                <div
                  className="fs-focus-nav fs-entry-pill rounded-lg"
                  style={{ "--fs-delay": "95ms" } as React.CSSProperties}
                >
                  <DeviceModeSwitcher />
                </div>
                <div
                  className="fs-focus-nav fs-entry-pill rounded-lg"
                  style={{ "--fs-delay": "130ms" } as React.CSSProperties}
                >
                  <ThemeToggleButton />
                </div>
                <div
                  className="fs-focus-nav fs-entry-pill rounded-lg"
                  style={{ "--fs-delay": "195ms" } as React.CSSProperties}
                >
                  <LanguageSelector compact />
                </div>
                <div
                  className="fs-focus-nav fs-entry-pill rounded-lg"
                  style={{ "--fs-delay": "260ms" } as React.CSSProperties}
                >
                  <NotificationCenter />
                </div>
                <div
                  className="fs-focus-nav fs-entry-pill rounded-full"
                  style={{ "--fs-delay": "310ms" } as React.CSSProperties}
                >
                  <NavbarProfileMenu />
                </div>
              </div>
            </div>
          )}

          <main
            className={`relative z-10 fs-entry-canvas flex-1 min-w-0 overflow-y-auto ${
              isPhoneMode ? "px-3.5 pt-[98px] pb-24" : "p-5 lg:p-6"
            }`}
          >
            <Suspense fallback={<RouteFallback />}>
              <Routes>
                <Route path="/" element={<DashboardPage />} />
                <Route path="/users" element={<SystemUsersPage />} />
                <Route path="/devices" element={<DevicesPage />} />
                <Route path="/connectors" element={<ConnectorsPage />} />
                <Route path="/services" element={<ServicesPage />} />
                <Route path="/policies" element={<SecurityPoliciesPage />} />
                <Route path="/sessions" element={<SessionsPage />} />
                <Route path="/transactions" element={<TransactionHistoryPage />} />
                <Route path="/investigation" element={<InvestigationPage />} />
                <Route path="/recipient-lookup" element={<RecipientLookupSection />} />
                <Route path="/graph" element={<GraphNetworkPage />} />
                <Route path="/alerts" element={<AlertsPage />} />
                <Route path="/audit-logs" element={<AuditLogsPage />} />
                <Route path="/analytics" element={<AnalyticsPage />} />
                <Route path="/reports" element={<IncidentReportsPage />} />
                <Route path="/profile" element={<ProfilePage />} />
                <Route path="*" element={<Navigate to="/" replace />} />
              </Routes>
            </Suspense>
          </main>
        </div>
        <FraudShieldAssistant />
      </div>
    </RiskDecisionProvider>
  );
};

export const App: React.FC = () => {
  return (
    <BrowserRouter>
      <ThemeProvider>
        <AuthProvider>
          <LanguageProvider>
            <DeviceModeProvider>
              <ProtectedShell />
            </DeviceModeProvider>
          </LanguageProvider>
        </AuthProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
};

export default App;
