import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, KeyRound, ShieldOff } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { fetchAgentById, revokeAgent, rotateAgentToken } from "../services/agents";
import { fetchApprovals } from "../services/approvals";
import { fetchAuditLogs } from "../services/audit";
import { formatTimestamp } from "../utils/format";
import { ConnectAgentPanel } from "../components/agents/ConnectAgentPanel";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { ScopeChip, StatusBadge } from "../components/common/StatusBadge";
import {
  ConfirmDialog,
  CopyButton,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  Modal,
} from "../components/common/UiPrimitives";
import { AdminAuthGate } from "../components/layout/AdminAuthGate";
import { PageHeader } from "../components/layout/PageHeader";
import type { AuditLogEntry } from "../types/api";

export function AgentDetails() {
  const { taskId = "" } = useParams<{ taskId: string }>();
  const { isAuthenticated, apiConfig, baseUrl, activeWorkspace } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();
  const [confirmOpen, setConfirmOpen] = useState(false);
  const [rotateConfirmOpen, setRotateConfirmOpen] = useState(false);
  const [rotatedToken, setRotatedToken] = useState<string | null>(null);

  const canRotate = activeWorkspace?.role === "OWNER" || activeWorkspace?.role === "ADMIN";

  const agentQuery = useQuery({
    queryKey: ["agent", taskId, apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchAgentById(apiConfig, taskId),
    enabled: isAuthenticated && Boolean(taskId),
  });

  const logsQuery = useQuery({
    queryKey: ["audit-logs", "agent", taskId, apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchAuditLogs(apiConfig, { task_id: taskId, limit: 50 }),
    enabled: isAuthenticated && Boolean(taskId),
  });

  const approvalsQuery = useQuery({
    queryKey: ["approvals", "agent", taskId, apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchApprovals(apiConfig, { task_id: taskId, limit: 50 }),
    enabled: isAuthenticated && Boolean(taskId),
  });

  const revokeMutation = useMutation({
    mutationFn: () => revokeAgent(apiConfig, taskId),
    onSuccess: (res) => {
      setConfirmOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["agent", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["agents"] });
      showToast({
        variant: "warning",
        title: "Agent revoked",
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

  const rotateMutation = useMutation({
    mutationFn: () => rotateAgentToken(apiConfig, taskId),
    onSuccess: (res) => {
      setRotateConfirmOpen(false);
      setRotatedToken(res.access_token);
      void queryClient.invalidateQueries({ queryKey: ["agent", taskId] });
      void queryClient.invalidateQueries({ queryKey: ["agents"] });
      showToast({
        variant: "success",
        title: "Token rotated",
        message: "Previous token is now invalid. Copy the new token.",
      });
    },
    onError: (err) => {
      setRotateConfirmOpen(false);
      showToast({
        variant: "error",
        title: "Rotation failed",
        message: err instanceof Error ? err.message : "Could not rotate token",
      });
    },
  });

  if (!isAuthenticated) {
    return (
      <div>
        <PageHeader title="Agent Details" description="Inspect agent identity, scopes, and activity." />
        <AdminAuthGate />
      </div>
    );
  }

  const columns: DataColumn<AuditLogEntry>[] = [
    {
      key: "time",
      header: "Timestamp",
      render: (row) => (
        <span className="font-mono text-[12px] text-[#A1A1AA]">
          {formatTimestamp(row.created_at)}
        </span>
      ),
    },
    {
      key: "tool",
      header: "Tool",
      render: (row) => (
        <code className="font-mono text-[12px] text-[#A855F7]">{row.tool_name}</code>
      ),
    },
    {
      key: "decision",
      header: "Decision",
      render: (row) => <StatusBadge status={row.decision} />,
    },
    {
      key: "reason",
      header: "Reason",
      render: (row) => <span className="text-[12px] text-[#A1A1AA]">{row.reason}</span>,
    },
  ];

  return (
    <div className="space-y-6">
      <div className="flex items-center gap-2 text-[12px] text-[#A1A1AA]">
        <Link to="/agents" className="inline-flex items-center gap-1 hover:text-[#A855F7]">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Agents
        </Link>
      </div>

      {agentQuery.isLoading ? (
        <LoadingSkeleton rows={4} />
      ) : agentQuery.error || !agentQuery.data ? (
        <ErrorState
          message={
            agentQuery.error instanceof Error
              ? agentQuery.error.message
              : "Agent not found"
          }
        />
      ) : (
        <>
          <PageHeader
            title={agentQuery.data.name}
            description={`Identity ${agentQuery.data.task_id}`}
            actions={
              !agentQuery.data.is_revoked ? (
                <div className="flex flex-wrap gap-2">
                  {canRotate && (
                    <button
                      type="button"
                      onClick={() => setRotateConfirmOpen(true)}
                      className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#A855F7]/40 bg-[#A855F7]/10 px-3.5 text-[13px] font-medium text-[#A855F7] hover:bg-[#A855F7]/20"
                    >
                      <KeyRound className="h-4 w-4" />
                      Rotate Token
                    </button>
                  )}
                  <button
                    type="button"
                    onClick={() => setConfirmOpen(true)}
                    className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#EF4444]/40 bg-[#EF4444]/10 px-3.5 text-[13px] font-medium text-[#EF4444] hover:bg-[#EF4444]/20"
                  >
                    <ShieldOff className="h-4 w-4" />
                    Revoke Agent
                  </button>
                </div>
              ) : (
                <StatusBadge status="REVOKED" />
              )
            }
          />

          <div className="grid grid-cols-1 gap-4 rounded-[10px] border border-[#292929] bg-[#141414] p-5 md:grid-cols-4">
            <div>
              <p className="text-[11px] uppercase tracking-wider text-[#A1A1AA]">Agent ID</p>
              <div className="mt-1.5 flex items-center gap-2">
                <code className="truncate font-mono text-[12px] text-[#FFFFFF]">
                  {agentQuery.data.task_id}
                </code>
                <CopyButton text={agentQuery.data.task_id} label="Copy" />
              </div>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-[#A1A1AA]">Connection</p>
              <div className="mt-1.5">
                {agentQuery.data.is_revoked ? (
                  <StatusBadge status="REVOKED" label="Revoked" />
                ) : agentQuery.data.last_used_at ? (
                  <StatusBadge status="ACTIVE" label={`Connected (${agentQuery.data.execution_count ?? 0})`} />
                ) : (
                  <StatusBadge status="PENDING" label="Never Connected" />
                )}
              </div>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-[#A1A1AA]">Created</p>
              <p className="mt-1.5 text-[13px] text-[#FFFFFF]">
                {formatTimestamp(agentQuery.data.created_at)}
              </p>
            </div>
            <div>
              <p className="text-[11px] uppercase tracking-wider text-[#A1A1AA]">Assigned Scopes</p>
              <div className="mt-1.5 flex flex-wrap gap-1.5">
                {agentQuery.data.scopes.length > 0 ? (
                  agentQuery.data.scopes.map((s) => <ScopeChip key={s} scope={s} />)
                ) : (
                  <span className="text-[12px] text-[#A1A1AA]">None</span>
                )}
              </div>
            </div>
          </div>

          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <section className="space-y-3 xl:col-span-2">
              <h2 className="text-[16px] font-semibold text-[#FFFFFF]">
                Recent Audit Events ({logsQuery.data?.length ?? 0})
              </h2>
              <DataTable
                columns={columns}
                rows={logsQuery.data ?? []}
                rowKey={(row) => row.id}
                emptyState={
                  <EmptyState
                    title="No events recorded"
                    description="This agent has not made any gateway tool calls yet."
                  />
                }
              />
            </section>

            <section className="space-y-3">
              <h2 className="text-[16px] font-semibold text-[#FFFFFF]">
                Approval History ({approvalsQuery.data?.length ?? 0})
              </h2>
              <div className="rounded-[10px] border border-[#292929] bg-[#141414] p-4">
                {!approvalsQuery.data || approvalsQuery.data.length === 0 ? (
                  <EmptyState
                    title="No approval requests"
                    description="Human-in-the-loop requests triggered by this agent appear here."
                  />
                ) : (
                  <div className="space-y-2.5">
                    {approvalsQuery.data.slice(0, 8).map((appr) => (
                      <div
                        key={appr.id}
                        className="rounded-lg border border-[#292929] bg-[#1A1A1A] p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <code className="font-mono text-[12px] text-[#A855F7]">
                            {appr.tool_name}
                          </code>
                          <StatusBadge status={appr.status} />
                        </div>
                        <p className="mt-1 text-[12px] text-[#A1A1AA]">{appr.reason}</p>
                        <p className="mt-1 font-mono text-[11px] text-[#A1A1AA]">
                          {formatTimestamp(appr.created_at)}
                        </p>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </div>

          <ConfirmDialog
            open={confirmOpen}
            onClose={() => setConfirmOpen(false)}
            onConfirm={() => revokeMutation.mutate()}
            title="Confirm Agent Revocation"
            message={`Are you sure you want to revoke "${agentQuery.data.name}"? All future requests using this token will be blocked.`}
            confirmLabel="Revoke Agent"
            tone="danger"
            isSubmitting={revokeMutation.isPending}
          />

          <ConfirmDialog
            open={rotateConfirmOpen}
            onClose={() => setRotateConfirmOpen(false)}
            onConfirm={() => rotateMutation.mutate()}
            title="Rotate Agent Token"
            message={`Rotating the token for "${agentQuery.data.name}" will immediately invalidate the previous token. Any running SDK or MCP clients must be updated with the new token.`}
            confirmLabel="Rotate Token"
            tone="warning"
            isSubmitting={rotateMutation.isPending}
          />

          <Modal
            open={Boolean(rotatedToken)}
            onClose={() => setRotatedToken(null)}
            title="New Agent Token Issued"
            description="Copy this token now. It is displayed only once and the previous token is now invalid."
          >
            {rotatedToken && (
              <div className="space-y-4">
                <div className="space-y-2 rounded-lg border border-[#A855F7]/40 bg-[#1A1A1A] p-3.5">
                  <div className="flex items-center justify-between text-[12px]">
                    <span className="text-[#A855F7]">New One-Time Access Token</span>
                    <CopyButton text={rotatedToken} label="Copy Token" />
                  </div>
                  <code className="block break-all font-mono text-[12px] text-[#22C55E]">
                    {rotatedToken}
                  </code>
                </div>
                <ConnectAgentPanel
                  baseUrl={baseUrl}
                  taskId={agentQuery.data.task_id}
                  accessToken={rotatedToken}
                />
                <div className="flex justify-end">
                  <button
                    type="button"
                    onClick={() => setRotatedToken(null)}
                    className="rounded-lg bg-[#A855F7] px-4 py-2 text-[13px] font-semibold text-[#080808]"
                  >
                    Done
                  </button>
                </div>
              </div>
            )}
          </Modal>
        </>
      )}
    </div>
  );
}
