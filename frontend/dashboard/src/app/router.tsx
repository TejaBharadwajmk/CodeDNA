import { Navigate, Route, Routes } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { AppShell } from "../components/layout/AppShell";
import { LoadingSkeleton } from "../components/common/UiPrimitives";
import { AgentDetails } from "../pages/AgentDetails";
import { Agents } from "../pages/Agents";
import { Approvals } from "../pages/Approvals";
import { AuditLogs } from "../pages/AuditLogs";
import { Documentation } from "../pages/Documentation";
import { ForgotPassword } from "../pages/ForgotPassword";
import { Integrations } from "../pages/Integrations";
import { Landing } from "../pages/Landing";
import { Login } from "../pages/Login";
import { Overview } from "../pages/Overview";
import { Policies } from "../pages/Policies";
import { Settings } from "../pages/Settings";
import { Signup } from "../pages/Signup";
import { Team } from "../pages/Team";

function ProtectedLayout() {
  const { isAuthenticated, isHydrating } = useAuth();
  if (isHydrating) {
    return (
      <div className="mx-auto max-w-4xl p-8">
        <LoadingSkeleton rows={6} />
      </div>
    );
  }
  if (!isAuthenticated) {
    return <Navigate to="/welcome" replace />;
  }
  return <AppShell />;
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/welcome" element={<Landing />} />
      <Route path="/login" element={<Login />} />
      <Route path="/signup" element={<Signup />} />
      <Route path="/forgot-password" element={<ForgotPassword />} />

      <Route element={<ProtectedLayout />}>
        <Route index element={<Overview />} />
        <Route path="agents" element={<Agents />} />
        <Route path="agents/:taskId" element={<AgentDetails />} />
        <Route path="policies" element={<Policies />} />
        <Route path="approvals" element={<Approvals />} />
        <Route path="audit-logs" element={<AuditLogs />} />
        <Route path="team" element={<Team />} />
        <Route path="integrations" element={<Integrations />} />
        <Route path="documentation" element={<Documentation />} />
        <Route path="settings" element={<Settings />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}
