import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Plus, Trash2, Users } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import {
  addWorkspaceMember,
  fetchWorkspaceMembers,
  removeWorkspaceMember,
  updateMemberRole,
} from "../services/workspaces";
import type { WorkspaceMember, WorkspaceRole } from "../types/api";
import { formatTimestamp } from "../utils/format";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { StatusBadge } from "../components/common/StatusBadge";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  Modal,
} from "../components/common/UiPrimitives";
import { PageHeader } from "../components/layout/PageHeader";

export function Team() {
  const { activeWorkspace, activeWorkspaceId, apiConfig } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();

  const [addOpen, setAddOpen] = useState(false);
  const [email, setEmail] = useState("");
  const [role, setRole] = useState<WorkspaceRole>("DEVELOPER");
  const [formError, setFormError] = useState<string | null>(null);

  const isOwner = activeWorkspace?.role === "OWNER";

  const membersQuery = useQuery({
    queryKey: ["workspace-members", activeWorkspaceId],
    queryFn: () => fetchWorkspaceMembers(apiConfig, activeWorkspaceId!),
    enabled: Boolean(activeWorkspaceId),
  });

  const addMutation = useMutation({
    mutationFn: () =>
      addWorkspaceMember(apiConfig, activeWorkspaceId!, { email, role }),
    onSuccess: (member) => {
      setAddOpen(false);
      setEmail("");
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["workspace-members"] });
      showToast({
        variant: "success",
        title: "Member added",
        message: `${member.email} joined as ${member.role}.`,
      });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Failed to add member");
    },
  });

  const roleMutation = useMutation({
    mutationFn: ({ userId, newRole }: { userId: string; newRole: WorkspaceRole }) =>
      updateMemberRole(apiConfig, activeWorkspaceId!, userId, newRole),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["workspace-members"] });
      showToast({ variant: "success", title: "Member role updated" });
    },
    onError: (err) => {
      showToast({
        variant: "error",
        title: "Role update failed",
        message: err instanceof Error ? err.message : "Could not update role",
      });
    },
  });

  const removeMutation = useMutation({
    mutationFn: (userId: string) =>
      removeWorkspaceMember(apiConfig, activeWorkspaceId!, userId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["workspace-members"] });
      showToast({ variant: "warning", title: "Member removed" });
    },
    onError: (err) => {
      showToast({
        variant: "error",
        title: "Remove failed",
        message: err instanceof Error ? err.message : "Could not remove member",
      });
    },
  });

  const columns: DataColumn<WorkspaceMember>[] = [
    {
      key: "name",
      header: "Member",
      render: (row) => (
        <div>
          <p className="font-medium text-[#FFFFFF]">{row.full_name}</p>
          <p className="text-[12px] text-[#A1A1AA]">{row.email}</p>
        </div>
      ),
    },
    {
      key: "role",
      header: "Role",
      render: (row) =>
        isOwner && row.role !== "OWNER" ? (
          <select
            aria-label={`Role for ${row.email}`}
            value={row.role}
            onChange={(e) =>
              roleMutation.mutate({
                userId: row.user_id,
                newRole: e.target.value as WorkspaceRole,
              })
            }
            className="h-8 rounded border border-[#292929] bg-[#1A1A1A] px-2 text-[12px] text-[#FFFFFF]"
          >
            <option value="ADMIN">ADMIN</option>
            <option value="DEVELOPER">DEVELOPER</option>
            <option value="VIEWER">VIEWER</option>
          </select>
        ) : (
          <StatusBadge status={row.role === "OWNER" ? "ACTIVE" : "CONSUMED"} label={row.role} />
        ),
    },
    {
      key: "joined",
      header: "Joined",
      render: (row) => (
        <span className="text-[12px] text-[#A1A1AA]">{formatTimestamp(row.created_at)}</span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) =>
        isOwner && row.role !== "OWNER" ? (
          <button
            type="button"
            onClick={() => removeMutation.mutate(row.user_id)}
            className="inline-flex items-center gap-1 rounded-md border border-[#EF4444]/40 bg-[#EF4444]/10 px-2.5 py-1 text-[12px] text-[#EF4444] hover:bg-[#EF4444]/20"
          >
            <Trash2 className="h-3.5 w-3.5" /> Remove
          </button>
        ) : (
          <span className="text-[11px] text-[#A1A1AA]">—</span>
        ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Team & Access Control"
        description={`Manage members and RBAC roles for ${activeWorkspace?.name || "your workspace"}.`}
        actions={
          isOwner ? (
            <button
              type="button"
              onClick={() => {
                setFormError(null);
                setAddOpen(true);
              }}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#A855F7] px-3.5 text-[13px] font-semibold text-[#080808]"
            >
              <Plus className="h-4 w-4" />
              Add Member
            </button>
          ) : undefined
        }
      />

      {membersQuery.error && (
        <ErrorState
          message={
            membersQuery.error instanceof Error
              ? membersQuery.error.message
              : "Failed to load members"
          }
        />
      )}

      {membersQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : (
        <DataTable
          columns={columns}
          rows={membersQuery.data ?? []}
          rowKey={(row) => row.membership_id}
          emptyState={
            <EmptyState
              icon={<Users className="h-5 w-5" />}
              title="No team members"
              description="Add registered CodeDNA users to collaborate in this workspace."
            />
          }
        />
      )}

      <Modal
        open={addOpen}
        onClose={() => setAddOpen(false)}
        title="Add Workspace Member"
        description="Assign a role to an existing CodeDNA user."
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            addMutation.mutate();
          }}
          className="space-y-4"
        >
          <div>
            <label htmlFor="member-email" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
              User Email
            </label>
            <input
              id="member-email"
              type="email"
              required
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              placeholder="teammate@company.com"
              className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF]"
            />
          </div>

          <div>
            <label htmlFor="member-role" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
              Role
            </label>
            <select
              id="member-role"
              value={role}
              onChange={(e) => setRole(e.target.value as WorkspaceRole)}
              className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF]"
            >
              <option value="ADMIN">ADMIN</option>
              <option value="DEVELOPER">DEVELOPER</option>
              <option value="VIEWER">VIEWER</option>
            </select>
          </div>

          {formError && (
            <div className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-[12px] text-[#EF4444]">
              {formError}
            </div>
          )}

          <div className="flex justify-end gap-2">
            <button
              type="button"
              onClick={() => setAddOpen(false)}
              className="rounded-lg border border-[#292929] bg-[#1A1A1A] px-3.5 py-2 text-[13px] text-[#FFFFFF]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={addMutation.isPending}
              className="rounded-lg bg-[#A855F7] px-4 py-2 text-[13px] font-semibold text-[#080808]"
            >
              {addMutation.isPending ? "Adding..." : "Add Member"}
            </button>
          </div>
        </form>
      </Modal>
    </div>
  );
}
