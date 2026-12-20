import { useState } from "react";
import { Outlet } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useAuth } from "../../context/AuthContext";
import { fetchApprovals } from "../../services/approvals";
import { Sidebar } from "./Sidebar";
import { Topbar } from "./Topbar";

export function AppShell() {
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const { isAuthenticated, apiConfig } = useAuth();

  const pendingQuery = useQuery({
    queryKey: ["approvals", "PENDING", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchApprovals(apiConfig, { status: "PENDING", limit: 100 }),
    enabled: isAuthenticated,
    refetchInterval: 15000,
  });

  const pendingCount = isAuthenticated ? pendingQuery.data?.length ?? 0 : 0;

  return (
    <div className="flex min-h-screen bg-[#080808] text-[#FFFFFF]">
      <Sidebar
        collapsed={collapsed}
        onToggleCollapse={() => setCollapsed((v) => !v)}
        mobileOpen={mobileOpen}
        onCloseMobile={() => setMobileOpen(false)}
        pendingApprovalsCount={pendingCount}
      />
      <div className="flex min-w-0 flex-1 flex-col">
        <Topbar
          onOpenMobile={() => setMobileOpen(true)}
          pendingApprovalsCount={pendingCount}
        />
        <main className="mx-auto w-full max-w-[1400px] flex-1 px-4 py-6 sm:px-6">
          <Outlet />
        </main>
      </div>
    </div>
  );
}
