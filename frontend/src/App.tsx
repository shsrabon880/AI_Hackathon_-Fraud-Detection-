import React, { Suspense, lazy, useEffect } from "react";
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
import { DashboardPage } from "./pages/DashboardPage";
import { LoginPage } from "./pages/LoginPage";
import { UserAgreementPage } from "./pages/UserAgreementPage";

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

  useEffect(() => {
    if (!justLoggedIn || !user || user.agreement_required) return;
    const timer = window.setTimeout(() => {
      clearJustLoggedIn();
    }, 2200);
    return () => window.clearTimeout(timer);
  }, [justLoggedIn, user, clearJustLoggedIn]);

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
        className={`relative min-h-screen bg-[#060913] text-slate-100 flex overflow-x-hidden ${
          justLoggedIn ? "fs-vault-entering" : ""
        }`}
      >
        {justLoggedIn && (
          <div
            aria-hidden="true"
            className="fs-entry-aurora pointer-events-none fixed inset-0 z-40 bg-[radial-gradient(ellipse_at_top_right,rgba(124,58,237,0.22),transparent_55%),radial-gradient(ellipse_at_top_left,rgba(56,189,248,0.14),transparent_50%)]"
          />
        )}
        <Sidebar />
        <div className="flex-1 min-w-0 flex flex-col">
          {/* Desktop Top Utility Bar: Language Selector + Real-Time Notification Center */}
          <div className="hidden md:flex h-12 px-6 border-b border-[#141b2e] bg-[#080c17]/75 items-center justify-between gap-3">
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
            <div className="flex items-center gap-3 fs-focus-group">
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
            </div>
          </div>

          <main className="fs-entry-canvas flex-1 min-w-0 overflow-y-auto px-4 pt-16 pb-20 md:p-5 lg:p-6">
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
