import { useState } from "react";
import { LogOut, Server, User, Building2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { renameWorkspace, deleteWorkspace } from "../services/workspaces";
import { StatusBadge } from "../components/common/StatusBadge";
import { PageHeader } from "../components/layout/PageHeader";

export function Settings() {
  const {
    baseUrl,
    setBaseUrl,
    user,
    activeWorkspace,
    activeWorkspaceId,
    logout,
    refreshSessionState,
    apiConfig,
    backendStatus,
    backendService,
    checkHealth,
  } = useAuth();
  const { showToast } = useToast();

  const [urlInput, setUrlInput] = useState(baseUrl);
  const [wsNameInput, setWsNameInput] = useState(activeWorkspace?.name || "");
  const [deleteConfirm, setDeleteConfirm] = useState("");

  const isOwner = activeWorkspace?.role === "OWNER";

  const handleTestConnection = async () => {
    setBaseUrl(urlInput);
    const ok = await checkHealth();
    showToast({
      variant: ok ? "success" : "error",
      title: ok ? "Gateway connected" : "Gateway unreachable",
      message: ok ? `Healthy response from ${urlInput}` : `Could not reach ${urlInput}/health`,
    });
  };

  const handleRenameWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId || !wsNameInput.trim()) return;
    try {
      await renameWorkspace(apiConfig, activeWorkspaceId, wsNameInput.trim());
      await refreshSessionState();
      showToast({ variant: "success", title: "Workspace renamed" });
    } catch (err) {
      showToast({
        variant: "error",
        title: "Rename failed",
        message: err instanceof Error ? err.message : "Could not rename workspace",
      });
    }
  };

  const handleDeleteWorkspace = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeWorkspaceId) return;
    try {
      await deleteWorkspace(apiConfig, activeWorkspaceId, deleteConfirm);
      setDeleteConfirm("");
      await refreshSessionState();
      showToast({ variant: "warning", title: "Workspace deleted" });
    } catch (err) {
      showToast({
        variant: "error",
        title: "Delete failed",
        message: err instanceof Error ? err.message : "Could not delete workspace",
      });
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Account & Workspace Settings"
        description="Manage your CodeDNA account, active workspace, and gateway connection."
      />

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* Account Profile */}
        <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-5 space-y-4">
          <div className="flex items-center gap-2">
            <User className="h-4 w-4 text-[#A855F7]" />
            <h2 className="text-[16px] font-semibold text-[#FFFFFF]">Account Profile</h2>
          </div>
          <dl className="space-y-2 text-[13px]">
            <div className="flex justify-between">
              <dt className="text-[#A1A1AA]">Name</dt>
              <dd className="text-[#FFFFFF]">{user?.full_name || "—"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#A1A1AA]">Email</dt>
              <dd className="text-[#FFFFFF]">{user?.email || "—"}</dd>
            </div>
            <div className="flex justify-between">
              <dt className="text-[#A1A1AA]">Workspace Role</dt>
              <dd className="font-mono text-[#A855F7]">{activeWorkspace?.role || "—"}</dd>
            </div>
          </dl>
          <button
            type="button"
            onClick={() => void logout()}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3.5 py-2 text-[12px] font-medium text-[#EF4444] hover:bg-[#EF4444]/20"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign out
          </button>
        </section>

        {/* Backend URL & Connection Test */}
        <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-5 space-y-4">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-2">
              <Server className="h-4 w-4 text-[#A855F7]" />
              <h2 className="text-[16px] font-semibold text-[#FFFFFF]">Gateway Connectivity</h2>
            </div>
            <StatusBadge
              status={backendStatus}
              label={backendStatus === "connected" ? "Connected" : backendStatus === "checking" ? "Checking" : "Disconnected"}
            />
          </div>

          <div>
            <label htmlFor="settings-base-url" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
              Gateway API URL
            </label>
            <input
              id="settings-base-url"
              type="url"
              value={urlInput}
              onChange={(e) => setUrlInput(e.target.value)}
              className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 font-mono text-[12px] text-[#FFFFFF]"
            />
          </div>

          <div className="flex items-center justify-between">
            <span className="text-[12px] text-[#A1A1AA]">Service: {backendService || "—"}</span>
            <button
              type="button"
              onClick={() => void handleTestConnection()}
              className="rounded-lg border border-[#292929] bg-[#1A1A1A] px-3.5 py-2 text-[12px] font-medium text-[#FFFFFF] hover:border-[#A855F7]/50"
            >
              Test Connection
            </button>
          </div>
        </section>

        {/* Workspace Settings */}
        {activeWorkspace && isOwner && (
          <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-5 space-y-4 lg:col-span-2">
            <div className="flex items-center gap-2">
              <Building2 className="h-4 w-4 text-[#A855F7]" />
              <h2 className="text-[16px] font-semibold text-[#FFFFFF]">Workspace Settings</h2>
            </div>

            <form onSubmit={handleRenameWorkspace} className="flex flex-wrap items-end gap-3">
              <div className="flex-1 min-w-[220px]">
                <label htmlFor="ws-rename" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
                  Workspace Name
                </label>
                <input
                  id="ws-rename"
                  type="text"
                  value={wsNameInput}
                  onChange={(e) => setWsNameInput(e.target.value)}
                  className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF]"
                />
              </div>
              <button
                type="submit"
                className="h-9 rounded-lg bg-[#A855F7] px-4 text-[13px] font-semibold text-[#080808]"
              >
                Save Name
              </button>
            </form>

            <form onSubmit={handleDeleteWorkspace} className="border-t border-[#292929] pt-4 flex flex-wrap items-end gap-3">
              <div className="flex-1 min-w-[220px]">
                <label htmlFor="ws-delete-confirm" className="mb-1.5 block text-[12px] font-medium text-[#EF4444]">
                  Danger Zone — Type "{activeWorkspace.name}" to delete workspace
                </label>
                <input
                  id="ws-delete-confirm"
                  type="text"
                  value={deleteConfirm}
                  onChange={(e) => setDeleteConfirm(e.target.value)}
                  placeholder={activeWorkspace.name}
                  className="h-9 w-full rounded-lg border border-[#EF4444]/40 bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF]"
                />
              </div>
              <button
                type="submit"
                className="h-9 rounded-lg bg-[#EF4444] px-4 text-[13px] font-semibold text-white"
              >
                Delete Workspace
              </button>
            </form>
          </section>
        )}
      </div>
    </div>
  );
}
