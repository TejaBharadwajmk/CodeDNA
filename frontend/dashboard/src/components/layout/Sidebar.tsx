import React from "react";
import { NavLink } from "react-router-dom";
import {
  LayoutDashboard,
  Bot,
  ShieldCheck,
  CheckSquare,
  ScrollText,
  Plug,
  BookOpen,
  Settings,
  PanelLeftClose,
  PanelLeftOpen,
  X,
  UserCheck,
  Users,
  Plus,
} from "lucide-react";
import { useAuth } from "../../context/AuthContext";

interface SidebarProps {
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  pendingApprovalsCount: number;
}

export function Sidebar({
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  pendingApprovalsCount,
}: SidebarProps) {
  const {
    user,
    workspaces,
    activeWorkspaceId,
    activeWorkspace,
    switchWorkspace,
    createWorkspace,
  } = useAuth();
  const [newWsOpen, setNewWsOpen] = React.useState(false);
  const [newWsName, setNewWsName] = React.useState("");

  const workspaceItems = [
    { to: "/", label: "Overview", icon: LayoutDashboard, end: true },
    { to: "/agents", label: "Agents", icon: Bot },
    { to: "/policies", label: "Policies", icon: ShieldCheck },
    {
      to: "/approvals",
      label: "Approval Center",
      icon: CheckSquare,
      badge: pendingApprovalsCount > 0 ? pendingApprovalsCount : undefined,
    },
    { to: "/audit-logs", label: "Audit Logs", icon: ScrollText },
    { to: "/team", label: "Team & Roles", icon: Users },
  ];

  const developerItems = [
    { to: "/integrations", label: "Integrations", icon: Plug },
    { to: "/documentation", label: "Documentation", icon: BookOpen },
  ];

  const renderLink = (item: {
    to: string;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    end?: boolean;
    badge?: number;
  }) => {
    const Icon = item.icon;
    return (
      <NavLink
        key={item.to}
        to={item.to}
        end={item.end}
        onClick={onCloseMobile}
        title={collapsed ? item.label : undefined}
        className={({ isActive }) =>
          `group relative flex items-center gap-3 rounded-lg px-3 py-2 text-[13px] font-medium transition-colors ${
            isActive
              ? "bg-[#A855F7]/15 text-[#FFFFFF]"
              : "text-[#A1A1AA] hover:bg-[#141414] hover:text-[#FFFFFF]"
          }`
        }
      >
        {({ isActive }) => (
          <>
            {isActive && (
              <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-[#A855F7]" />
            )}
            <Icon
              className={`h-4 w-4 shrink-0 ${
                isActive ? "text-[#A855F7]" : "text-[#A1A1AA] group-hover:text-[#FFFFFF]"
              }`}
            />
            {!collapsed && (
              <span className="flex-1 truncate">{item.label}</span>
            )}
            {!collapsed && item.badge !== undefined && (
              <span className="rounded-full bg-[#F59E0B]/20 px-1.5 py-0.5 text-[11px] font-semibold text-[#F59E0B]">
                {item.badge}
              </span>
            )}
          </>
        )}
      </NavLink>
    );
  };

  const sidebarContent = (
    <div className="flex h-full flex-col border-r border-[#292929] bg-[#0D0D0D]">
      {/* Brand header */}
      <div className="flex h-14 items-center justify-between border-b border-[#292929] px-3.5">
        <div className="flex items-center gap-2.5 overflow-hidden">
          {collapsed ? (
            <img
              src="/assets/codedna-symbol.svg"
              alt="CodeDNA"
              className="h-7 w-7 shrink-0 object-contain"
            />
          ) : (
            <img
              src="/assets/codedna-logo.svg"
              alt="CodeDNA"
              className="h-7 w-auto shrink-0 object-contain"
            />
          )}
        </div>
        <button
          type="button"
          onClick={onToggleCollapse}
          aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
          className="hidden rounded-md p-1 text-[#A1A1AA] hover:bg-[#141414] hover:text-[#FFFFFF] lg:inline-flex"
        >
          {collapsed ? (
            <PanelLeftOpen className="h-4 w-4" />
          ) : (
            <PanelLeftClose className="h-4 w-4" />
          )}
        </button>
        <button
          type="button"
          onClick={onCloseMobile}
          aria-label="Close navigation"
          className="rounded-md p-1 text-[#A1A1AA] hover:bg-[#141414] hover:text-[#FFFFFF] lg:hidden"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Workspace Switcher */}
      {!collapsed && workspaces.length > 0 && (
        <div className="border-b border-[#292929] px-3 py-2.5">
          <div className="mb-1 flex items-center justify-between">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
              Workspace
            </span>
            <button
              type="button"
              onClick={() => setNewWsOpen((v) => !v)}
              aria-label="Create new workspace"
              className="rounded p-0.5 text-[#A1A1AA] hover:bg-[#141414] hover:text-[#A855F7]"
            >
              <Plus className="h-3.5 w-3.5" />
            </button>
          </div>
          <select
            aria-label="Active workspace"
            value={activeWorkspaceId || ""}
            onChange={(e) => void switchWorkspace(e.target.value)}
            className="h-8 w-full rounded-md border border-[#292929] bg-[#1A1A1A] px-2 text-[12px] font-medium text-[#FFFFFF] outline-none focus:border-[#A855F7]"
          >
            {workspaces.map((ws) => (
              <option key={ws.id} value={ws.id} className="bg-[#141414]">
                {ws.name} ({ws.role})
              </option>
            ))}
          </select>
          {newWsOpen && (
            <form
              onSubmit={async (e) => {
                e.preventDefault();
                if (!newWsName.trim()) return;
                await createWorkspace(newWsName.trim());
                setNewWsName("");
                setNewWsOpen(false);
              }}
              className="mt-2 flex gap-1.5"
            >
              <input
                type="text"
                value={newWsName}
                onChange={(e) => setNewWsName(e.target.value)}
                placeholder="New workspace..."
                className="h-7 min-w-0 flex-1 rounded border border-[#292929] bg-[#1A1A1A] px-2 text-[11px] text-[#FFFFFF]"
              />
              <button
                type="submit"
                className="rounded bg-[#A855F7] px-2 text-[11px] font-semibold text-[#080808]"
              >
                Add
              </button>
            </form>
          )}
        </div>
      )}

      {/* Navigation sections */}
      <nav aria-label="Main navigation" className="flex-1 space-y-5 overflow-y-auto px-2.5 py-4">
        <div>
          {!collapsed && (
            <div className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
              Workspace
            </div>
          )}
          <div className="space-y-0.5">{workspaceItems.map(renderLink)}</div>
        </div>

        <div>
          {!collapsed && (
            <div className="mb-1.5 px-3 text-[10px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
              Developer
            </div>
          )}
          <div className="space-y-0.5">{developerItems.map(renderLink)}</div>
        </div>
      </nav>

      {/* Bottom settings + admin profile */}
      <div className="space-y-1.5 border-t border-[#292929] p-2.5">
        {renderLink({ to: "/settings", label: "Settings", icon: Settings })}
        <div
          className={`flex items-center gap-2.5 rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 py-2 ${
            collapsed ? "justify-center" : ""
          }`}
        >
          <UserCheck className="h-4 w-4 shrink-0 text-[#22C55E]" />
          {!collapsed && (
            <div className="min-w-0 flex-1">
              <p className="truncate text-[12px] font-medium text-[#FFFFFF]">
                {user?.full_name || "Account"}
              </p>
              <p className="truncate text-[11px] text-[#A1A1AA]">
                {activeWorkspace?.role || "Member"}
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop fixed sidebar */}
      <aside
        className={`hidden shrink-0 transition-all duration-150 lg:block ${
          collapsed ? "w-[68px]" : "w-[240px]"
        }`}
      >
        <div className="sticky top-0 h-screen">{sidebarContent}</div>
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div className="fixed inset-0 z-40 flex lg:hidden">
          <div
            className="fixed inset-0 bg-black/70"
            onClick={onCloseMobile}
            aria-hidden="true"
          />
          <div className="relative z-50 w-[240px]">{sidebarContent}</div>
        </div>
      )}
    </>
  );
}
