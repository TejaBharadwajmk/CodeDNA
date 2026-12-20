import { Link, useLocation } from "react-router-dom";
import { Bell, Menu, LogOut, ShieldAlert } from "lucide-react";
import { useAuth } from "../../context/AuthContext";
import { StatusBadge } from "../common/StatusBadge";

const ROUTE_TITLES: Record<string, string> = {
  "/": "Security Overview",
  "/agents": "Agent Management",
  "/policies": "Policy Management",
  "/approvals": "Approval Center",
  "/audit-logs": "Audit Logs",
  "/integrations": "Integrations",
  "/documentation": "Documentation",
  "/team": "Team & Access Control",
  "/settings": "Settings",
};

export function Topbar({
  onOpenMobile,
  pendingApprovalsCount,
}: {
  onOpenMobile: () => void;
  pendingApprovalsCount: number;
}) {
  const location = useLocation();
  const {
    backendStatus,
    activeWorkspace,
    isAuthenticated,
    logout,
    checkHealth,
  } = useAuth();

  const pageTitle = location.pathname.startsWith("/agents/")
    ? "Agent Details"
    : ROUTE_TITLES[location.pathname] || "Control Center";

  const statusLabel =
    backendStatus === "connected"
      ? "Connected"
      : backendStatus === "checking"
        ? "Checking"
        : "Disconnected";

  return (
    <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-[#292929] bg-[#080808]/95 px-4 backdrop-blur-sm sm:px-6">
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onOpenMobile}
          aria-label="Open navigation menu"
          className="rounded-md border border-[#292929] bg-[#141414] p-1.5 text-[#A1A1AA] hover:text-[#FFFFFF] lg:hidden"
        >
          <Menu className="h-4 w-4" />
        </button>
        <div className="flex items-center gap-2 text-[13px]">
          <span className="hidden text-[#A1A1AA] sm:inline">CodeDNA</span>
          <span className="hidden text-[#292929] sm:inline">/</span>
          <span className="font-medium text-[#FFFFFF]">{pageTitle}</span>
        </div>
      </div>

      <div className="flex items-center gap-2.5 sm:gap-3">
        {activeWorkspace && (
          <span className="hidden rounded-md border border-[#292929] bg-[#1A1A1A] px-2 py-1 text-[11px] font-medium text-[#A1A1AA] sm:inline-flex">
            Workspace: <strong className="ml-1 text-[#FFFFFF]">{activeWorkspace.name}</strong>
          </span>
        )}

        <button
          type="button"
          onClick={() => void checkHealth()}
          title="Click to re-check gateway health"
          className="inline-flex items-center"
        >
          <StatusBadge status={backendStatus} label={statusLabel} />
        </button>

        <Link
          to="/approvals"
          aria-label="Pending approvals"
          className="relative rounded-lg border border-[#292929] bg-[#141414] p-1.5 text-[#A1A1AA] transition-colors hover:border-[#A855F7]/50 hover:text-[#FFFFFF]"
        >
          <Bell className="h-4 w-4" />
          {pendingApprovalsCount > 0 && (
            <span className="absolute -right-1 -top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#F59E0B] px-1 text-[10px] font-bold text-[#080808]">
              {pendingApprovalsCount}
            </span>
          )}
        </Link>

        {isAuthenticated ? (
          <button
            type="button"
            onClick={() => void logout()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#292929] bg-[#141414] px-2.5 py-1.5 text-[12px] font-medium text-[#A1A1AA] hover:border-[#EF4444]/40 hover:text-[#FFFFFF]"
          >
            <LogOut className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Sign out</span>
          </button>
        ) : (
          <Link
            to="/login"
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#A855F7]/40 bg-[#A855F7]/10 px-2.5 py-1.5 text-[12px] font-medium text-[#A855F7]"
          >
            <ShieldAlert className="h-3.5 w-3.5" />
            <span className="hidden sm:inline">Sign in</span>
          </Link>
        )}
      </div>
    </header>
  );
}
