import React, { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Bot, Plus, ShieldOff, Eye } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { createAgent, fetchAgents, revokeAgent } from "../services/agents";
import {
  SUPPORTED_SCOPES,
  type AgentTask,
  type AgentTaskCreated,
  type ScopeName,
} from "../types/api";
import { formatShortId, formatTimestamp } from "../utils/format";
import { ConnectAgentPanel } from "../components/agents/ConnectAgentPanel";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { ScopeChip, StatusBadge } from "../components/common/StatusBadge";
import {
  ConfirmDialog,
  CopyButton,
  EmptyState,
  ErrorState,
  FilterDropdown,
  LoadingSkeleton,
  Modal,
  SearchInput,
} from "../components/common/UiPrimitives";
import { AdminAuthGate } from "../components/layout/AdminAuthGate";
import { PageHeader } from "../components/layout/PageHeader";

const PAGE_SIZE = 10;

export function Agents() {
  const { isAuthenticated, apiConfig, baseUrl } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();

  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<"ALL" | "ACTIVE" | "REVOKED">("ALL");
  const [page, setPage] = useState(1);

  const [createOpen, setCreateOpen] = useState(false);
  const [agentName, setAgentName] = useState("");
  const [selectedScopes, setSelectedScopes] = useState<ScopeName[]>(["notes:read"]);
  const [formError, setFormError] = useState<string | null>(null);
  const [createdResult, setCreatedResult] = useState<AgentTaskCreated | null>(null);

  const [revokeTarget, setRevokeTarget] = useState<AgentTask | null>(null);

  const agentsQuery = useQuery({
    queryKey: ["agents", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchAgents(apiConfig),
    enabled: isAuthenticated,
  });

  const createMutation = useMutation({
    mutationFn: (payload: { name: string; scopes: ScopeName[] }) =>
      createAgent(apiConfig, payload),
    onSuccess: (data) => {
      setCreatedResult(data);
      setFormError(null);
      void queryClient.invalidateQueries({ queryKey: ["agents"] });
      showToast({
        variant: "success",
        title: "Agent registered",
        message: `Issued one-time access token for ${data.name}.`,
      });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Failed to register agent");
    },
  });

  const revokeMutation = useMutation({
    mutationFn: (taskId: string) => revokeAgent(apiConfig, taskId),
    onSuccess: (res) => {
      setRevokeTarget(null);
      void queryClient.invalidateQueries({ queryKey: ["agents"] });
      showToast({
        variant: "warning",
        title: "Agent token revoked",
        message: res.message,
      });
    },
    onError: (err) => {
      showToast({
        variant: "error",
        title: "Revocation failed",
        message: err instanceof Error ? err.message : "Could not revoke agent",
      });
    },
  });

  const filtered = useMemo(() => {
    const list = agentsQuery.data ?? [];
    return list.filter((agent) => {
      if (statusFilter === "ACTIVE" && agent.is_revoked) return false;
      if (statusFilter === "REVOKED" && !agent.is_revoked) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        return (
          agent.name.toLowerCase().includes(q) ||
          agent.task_id.toLowerCase().includes(q) ||
          agent.scopes.some((s) => s.toLowerCase().includes(q))
        );
      }
      return true;
    });
  }, [agentsQuery.data, search, statusFilter]);

  const totalPages = Math.max(1, Math.ceil(filtered.length / PAGE_SIZE));
  const paged = filtered.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE);

  if (!isAuthenticated) {
    return (
      <div>
        <PageHeader
          title="Agent Management"
          description="Manage AI agent identities, credentials and permissions."
        />
        <AdminAuthGate />
      </div>
    );
  }

  const toggleScope = (scope: ScopeName) => {
    setSelectedScopes((prev) =>
      prev.includes(scope) ? prev.filter((s) => s !== scope) : [...prev, scope],
    );
  };

  const handleOpenCreate = () => {
    setAgentName("");
    setSelectedScopes(["notes:read"]);
    setFormError(null);
    setCreatedResult(null);
    setCreateOpen(true);
  };

  const handleCloseCreate = () => {
    setCreateOpen(false);
    // Discard plaintext token from memory when closing modal
    setCreatedResult(null);
    setFormError(null);
  };

  const handleCreateSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!agentName.trim()) {
      setFormError("Agent name is required");
      return;
    }
    createMutation.mutate({
      name: agentName.trim(),
      scopes: selectedScopes,
    });
  };

  const columns: DataColumn<AgentTask>[] = [
    {
      key: "name",
      header: "Agent Name",
      render: (row) => (
        <Link
          to={`/agents/${row.task_id}`}
          className="font-medium text-[#FFFFFF] hover:text-[#A855F7]"
        >
          {row.name}
        </Link>
      ),
    },
    {
      key: "id",
      header: "Agent ID",
      render: (row) => (
        <div className="flex items-center gap-2">
          <code className="font-mono text-[12px] text-[#A1A1AA]">
            {formatShortId(row.task_id, 12)}
          </code>
          <CopyButton text={row.task_id} label="ID" />
        </div>
      ),
    },
    {
      key: "status",
      header: "Connection",
      render: (row) => {
        const isExpired = Boolean(row.expires_at && new Date(row.expires_at).getTime() <= Date.now());
        if (row.is_revoked) return <StatusBadge status="REVOKED" label="Revoked" />;
        if (isExpired) return <StatusBadge status="EXPIRED" label="Expired" />;
        if (row.last_used_at) return <StatusBadge status="ACTIVE" label={`Connected (${row.execution_count ?? 0})`} />;
        return <StatusBadge status="PENDING" label="Never Connected" />;
      },
    },
    {
      key: "scopes",
      header: "Scopes",
      render: (row) => (
        <div className="flex flex-wrap gap-1">
          {row.scopes.length > 0 ? (
            row.scopes.map((scope) => <ScopeChip key={scope} scope={scope} />)
          ) : (
            <span className="text-[12px] text-[#A1A1AA]">None</span>
          )}
        </div>
      ),
    },
    {
      key: "created_at",
      header: "Created",
      render: (row) => (
        <span className="whitespace-nowrap text-[12px] text-[#A1A1AA]">
          {formatTimestamp(row.created_at)}
        </span>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) => (
        <div className="flex items-center gap-2">
          <Link
            to={`/agents/${row.task_id}`}
            className="inline-flex items-center gap-1 rounded-md border border-[#292929] bg-[#1A1A1A] px-2.5 py-1 text-[12px] font-medium text-[#FFFFFF] hover:border-[#A855F7]/50"
          >
            <Eye className="h-3.5 w-3.5" />
            Details
          </Link>
          {!row.is_revoked && (
            <button
              type="button"
              onClick={() => setRevokeTarget(row)}
              className="inline-flex items-center gap-1 rounded-md border border-[#EF4444]/40 bg-[#EF4444]/10 px-2.5 py-1 text-[12px] font-medium text-[#EF4444] hover:bg-[#EF4444]/20"
            >
              <ShieldOff className="h-3.5 w-3.5" />
              Revoke
            </button>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Agent Management"
        description="Manage AI agent identities, credentials and permissions."
        actions={
          <button
            type="button"
            onClick={handleOpenCreate}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#A855F7] px-3.5 text-[13px] font-semibold text-[#080808] transition-colors hover:bg-[#A855F7]/90"
          >
            <Plus className="h-4 w-4" />
            Register Agent
          </button>
        }
      />

      <div className="flex flex-wrap items-center gap-3">
        <SearchInput
          value={search}
          onChange={(v) => {
            setSearch(v);
            setPage(1);
          }}
          placeholder="Search by agent name, ID, or scope..."
          ariaLabel="Search agents"
        />
        <FilterDropdown
          ariaLabel="Filter agents by status"
          value={statusFilter}
          onChange={(v) => {
            setStatusFilter(v as "ALL" | "ACTIVE" | "REVOKED");
            setPage(1);
          }}
          options={[
            { label: "All Statuses", value: "ALL" },
            { label: "Active", value: "ACTIVE" },
            { label: "Revoked", value: "REVOKED" },
          ]}
        />
      </div>

      {agentsQuery.error && (
        <ErrorState
          message={
            agentsQuery.error instanceof Error
              ? agentsQuery.error.message
              : "Failed to load agents"
          }
          onRetry={() => void agentsQuery.refetch()}
        />
      )}

      {agentsQuery.isLoading ? (
        <LoadingSkeleton rows={5} />
      ) : (
        <>
          <DataTable
            columns={columns}
            rows={paged}
            rowKey={(row) => row.task_id}
            emptyState={
              <EmptyState
                icon={<Bot className="h-5 w-5" />}
                title="No matching agents"
                description="Register an AI agent identity to issue scoped bearer credentials."
                action={
                  <button
                    type="button"
                    onClick={handleOpenCreate}
                    className="rounded-lg bg-[#A855F7] px-3.5 py-2 text-[12px] font-semibold text-[#080808]"
                  >
                    + Register Agent
                  </button>
                }
              />
            }
          />

          {totalPages > 1 && (
            <div className="flex items-center justify-between text-[12px] text-[#A1A1AA]">
              <span>
                Page {page} of {totalPages} ({filtered.length} agents)
              </span>
              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={page <= 1}
                  onClick={() => setPage((p) => p - 1)}
                  className="rounded-md border border-[#292929] bg-[#141414] px-3 py-1 text-[#FFFFFF] disabled:opacity-40"
                >
                  Previous
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages}
                  onClick={() => setPage((p) => p + 1)}
                  className="rounded-md border border-[#292929] bg-[#141414] px-3 py-1 text-[#FFFFFF] disabled:opacity-40"
                >
                  Next
                </button>
              </div>
            </div>
          )}
        </>
      )}

      {/* Create Agent Modal */}
      <Modal
        open={createOpen}
        onClose={handleCloseCreate}
        title={createdResult ? "Agent Registered — Save Access Token" : "Register AI Agent"}
        description={
          createdResult
            ? "Store this credential securely. It is never stored in plaintext or retrievable again."
            : "Issue a new scoped identity with hashed bearer authentication."
        }
      >
        {createdResult ? (
          <div className="space-y-4">
            <div className="flex items-start gap-3 rounded-lg border border-[#F59E0B]/40 bg-[#F59E0B]/10 p-3.5 text-[12px] text-[#F59E0B]">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              <span>
                This access token is displayed <strong>only once</strong> and is not persisted in browser storage. Copy it now.
              </span>
            </div>

            <div className="space-y-2 rounded-lg border border-[#292929] bg-[#1A1A1A] p-3.5">
              <div className="flex items-center justify-between text-[12px]">
                <span className="text-[#A1A1AA]">Task ID</span>
                <CopyButton text={createdResult.task_id} label="Copy ID" />
              </div>
              <code className="block break-all font-mono text-[12px] text-[#FFFFFF]">
                {createdResult.task_id}
              </code>
            </div>

            <div className="space-y-2 rounded-lg border border-[#A855F7]/40 bg-[#1A1A1A] p-3.5">
              <div className="flex items-center justify-between text-[12px]">
                <span className="text-[#A855F7]">One-Time Access Token</span>
                <CopyButton text={createdResult.access_token} label="Copy Token" />
              </div>
              <code className="block break-all font-mono text-[12px] text-[#22C55E]">
                {createdResult.access_token}
              </code>
            </div>

            <ConnectAgentPanel
              baseUrl={baseUrl}
              taskId={createdResult.task_id}
              accessToken={createdResult.access_token}
            />

            <div className="flex justify-end pt-2">
              <button
                type="button"
                onClick={handleCloseCreate}
                className="rounded-lg bg-[#A855F7] px-4 py-2 text-[13px] font-semibold text-[#080808]"
              >
                Done
              </button>
            </div>
          </div>
        ) : (
          <form onSubmit={handleCreateSubmit} className="space-y-4">
            <div>
              <label
                htmlFor="agent-name-input"
                className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]"
              >
                Agent Name
              </label>
              <input
                id="agent-name-input"
                type="text"
                value={agentName}
                onChange={(e) => setAgentName(e.target.value)}
                placeholder="e.g. research-assistant"
                maxLength={100}
                required
                className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
              />
            </div>

            <div>
              <span className="mb-2 block text-[12px] font-medium text-[#A1A1AA]">
                Authorized Scopes
              </span>
              <div className="grid grid-cols-2 gap-2">
                {SUPPORTED_SCOPES.map((scope) => {
                  const checked = selectedScopes.includes(scope);
                  return (
                    <label
                      key={scope}
                      className={`flex cursor-pointer items-center gap-2.5 rounded-lg border px-3 py-2 text-[12px] transition-colors ${
                        checked
                          ? "border-[#A855F7]/60 bg-[#A855F7]/10 text-[#FFFFFF]"
                          : "border-[#292929] bg-[#1A1A1A] text-[#A1A1AA]"
                      }`}
                    >
                      <input
                        type="checkbox"
                        checked={checked}
                        onChange={() => toggleScope(scope)}
                        className="accent-[#A855F7]"
                      />
                      <span className="font-mono">{scope}</span>
                    </label>
                  );
                })}
              </div>
            </div>

            {formError && (
              <div className="rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3 py-2 text-[12px] text-[#EF4444]">
                {formError}
              </div>
            )}

            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={handleCloseCreate}
                className="rounded-lg border border-[#292929] bg-[#1A1A1A] px-3.5 py-2 text-[13px] font-medium text-[#FFFFFF]"
              >
                Cancel
              </button>
              <button
                type="submit"
                disabled={createMutation.isPending}
                className="rounded-lg bg-[#A855F7] px-4 py-2 text-[13px] font-semibold text-[#080808] disabled:opacity-50"
              >
                {createMutation.isPending ? "Registering..." : "Create Agent"}
              </button>
            </div>
          </form>
        )}
      </Modal>

      <ConfirmDialog
        open={Boolean(revokeTarget)}
        onClose={() => setRevokeTarget(null)}
        onConfirm={() => revokeTarget && revokeMutation.mutate(revokeTarget.task_id)}
        title="Revoke Agent Access"
        message={`Revoking "${revokeTarget?.name}" immediately rejects all future REST, SDK, and MCP requests using its token. This cannot be undone.`}
        confirmLabel="Revoke Access"
        tone="danger"
        isSubmitting={revokeMutation.isPending}
      />
    </div>
  );
}
