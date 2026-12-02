import React, { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { FraudShieldAssistant } from "./components/FraudShieldAssistant";
import { LanguageSelector } from "./components/LanguageSelector";
import { NotificationCenter } from "./components/NotificationCenter";
import { Sidebar } from "./components/Sidebar";
import { ThemeToggleButton } from "./components/ThemeToggleButton";
import { AuthProvider, useAuth } from "./context/AuthContext";
import { LanguageProvider } from "./context/LanguageContext";
import { RiskDecisionProvider } from "./context/RiskDecisionContext";
import { ThemeProvider } from "./context/ThemeContext";
import { LoginPage } from "./pages/LoginPage";
import { UserAgreementPage } from "./pages/UserAgreementPage";

// Route-based code splitting for fast initial load & mobile performance
const DashboardPage = lazy(() =>
  import("./pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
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
  <div className="p-8 text-xs text-slate-400">Loading module...</div>
);

const ProtectedShell: React.FC = () => {
  const { user, loading, justLoggedIn, entrySeq } = useAuth();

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

  const firstName = (user.full_name || "User").trim().split(/\s+/)[0] || "User";

  return (
    <RiskDecisionProvider>
      <div
        key={`portal-${entrySeq}`}
        className={`relative min-h-screen bg-[#060913] text-slate-100 flex overflow-x-hidden ${
          justLoggedIn ? "fs-portal-shell-enter" : ""
        }`}
      >
        {/* Non-blocking frosted dissolve lens + top light beam on login entry */}
        {justLoggedIn && (
          <div className="pointer-events-none fixed inset-0 z-[60] overflow-hidden">
            <div className="absolute inset-0 fs-portal-curtain" />
            <div className="absolute top-0 inset-x-0 h-[2px] bg-gradient-to-r from-transparent via-purple-400 to-cyan-400 shadow-[0_0_16px_rgba(167,139,250,0.9)] fs-portal-beam" />
          </div>
        )}

        <Sidebar />
        <div className="flex-1 min-w-0 flex flex-col">
          {/* Desktop Top Utility Bar: Welcome Greeting + Controls */}
          <div className="hidden md:flex h-12 px-6 border-b border-[#141b2e] bg-[#080c17]/75 items-center justify-between gap-3">
            <div className="flex items-center gap-3 min-w-0">
              <span className="text-xs font-semibold text-slate-300 tracking-wide truncate">
                FinSphere AI – FraudShield
              </span>
              <span
                style={{ "--fs-stagger": 0 } as React.CSSProperties}
                className={`fs-welcome-pill inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full bg-purple-500/12 border border-purple-500/30 text-[11px] font-medium text-purple-200 ${
                  justLoggedIn ? "fs-topbar-pill-enter" : ""
                }`}
              >
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
                <span>Welcome back, {firstName}!</span>
              </span>
            </div>
            <div className="flex items-center gap-3 fs-focus-group">
              <div
                style={{ "--fs-stagger": 1 } as React.CSSProperties}
                className={`fs-focus-nav rounded-lg ${justLoggedIn ? "fs-topbar-pill-enter" : ""}`}
              >
                <ThemeToggleButton />
              </div>
              <div
                style={{ "--fs-stagger": 2 } as React.CSSProperties}
                className={`fs-focus-nav rounded-lg ${justLoggedIn ? "fs-topbar-pill-enter" : ""}`}
              >
                <LanguageSelector compact />
              </div>
              <div
                style={{ "--fs-stagger": 3 } as React.CSSProperties}
                className={`fs-focus-nav rounded-lg ${justLoggedIn ? "fs-topbar-pill-enter" : ""}`}
              >
                <NotificationCenter />
              </div>
            </div>
          </div>

          <main className="flex-1 min-w-0 overflow-y-auto px-4 pt-16 pb-20 md:p-5 lg:p-6">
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
            <ProtectedShell />
          </LanguageProvider>
        </AuthProvider>
      </ThemeProvider>
    </BrowserRouter>
  );
};

export default App;
