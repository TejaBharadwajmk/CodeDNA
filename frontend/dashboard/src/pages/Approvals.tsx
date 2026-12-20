import { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Check, CheckSquare, ShieldCheck, X } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { fetchAgents } from "../services/agents";
import { approveRequest, fetchApprovals, rejectRequest } from "../services/approvals";
import type { ApprovalRecord, ApprovalStatus } from "../types/api";
import { formatRelativeExpiry, formatShortId, formatTimestamp } from "../utils/format";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { StatusBadge } from "../components/common/StatusBadge";
import {
  ConfirmDialog,
  CopyButton,
  DetailDrawer,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/UiPrimitives";
import { AdminAuthGate } from "../components/layout/AdminAuthGate";
import { PageHeader } from "../components/layout/PageHeader";

const TABS: { label: string; status: ApprovalStatus }[] = [
  { label: "Pending", status: "PENDING" },
  { label: "Approved", status: "APPROVED" },
  { label: "Rejected", status: "REJECTED" },
  { label: "Expired", status: "EXPIRED" },
  { label: "Consumed", status: "CONSUMED" },
];

export function Approvals() {
  const { isAuthenticated, apiConfig } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();

  const [activeTab, setActiveTab] = useState<ApprovalStatus>("PENDING");
  const [selected, setSelected] = useState<ApprovalRecord | null>(null);
  const [decisionNote, setDecisionNote] = useState("");
  const [pendingConfirm, setPendingConfirm] = useState<{
    approval: ApprovalRecord;
    action: "approve" | "reject";
  } | null>(null);

  const approvalsQuery = useQuery({
    queryKey: ["approvals", "all", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchApprovals(apiConfig, { limit: 200 }),
    enabled: isAuthenticated,
    refetchInterval: 10000,
  });

  const agentsQuery = useQuery({
    queryKey: ["agents", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchAgents(apiConfig),
    enabled: isAuthenticated,
  });

  const decisionMutation = useMutation({
    mutationFn: ({
      id,
      action,
      note,
    }: {
      id: string;
      action: "approve" | "reject";
      note?: string;
    }) =>
      action === "approve"
        ? approveRequest(apiConfig, id, note)
        : rejectRequest(apiConfig, id, note),
    onSuccess: (updated, vars) => {
      setPendingConfirm(null);
      setSelected(updated);
      setDecisionNote("");
      void queryClient.invalidateQueries({ queryKey: ["approvals"] });
      showToast({
        variant: vars.action === "approve" ? "success" : "warning",
        title: vars.action === "approve" ? "Approval granted" : "Request rejected",
        message: `Approval ${formatShortId(updated.id)} is now ${updated.status}.`,
      });
    },
    onError: (err) => {
      setPendingConfirm(null);
      showToast({
        variant: "error",
        title: "Decision failed",
        message: err instanceof Error ? err.message : "Could not record approval decision",
      });
    },
  });

  const allApprovals = approvalsQuery.data ?? [];
  const counts = useMemo(() => {
    const map: Record<ApprovalStatus, number> = {
      PENDING: 0,
      APPROVED: 0,
      REJECTED: 0,
      EXPIRED: 0,
      CONSUMED: 0,
    };
    for (const item of allApprovals) {
      map[item.status] = (map[item.status] || 0) + 1;
    }
    return map;
  }, [allApprovals]);

  const tabRows = useMemo(
    () => allApprovals.filter((a) => a.status === activeTab),
    [allApprovals, activeTab],
  );

  if (!isAuthenticated) {
    return (
      <div>
        <PageHeader
          title="Human Approval Center"
          description="Review sensitive AI agent operations before execution."
        />
        <AdminAuthGate />
      </div>
    );
  }

  const agentMap = new Map((agentsQuery.data ?? []).map((a) => [a.task_id, a.name]));

  const columns: DataColumn<ApprovalRecord>[] = [
    {
      key: "id",
      header: "Approval ID",
      render: (row) => (
        <code className="font-mono text-[12px] text-[#A1A1AA]">
          {formatShortId(row.id, 10)}
        </code>
      ),
    },
    {
      key: "agent",
      header: "Agent",
      render: (row) => (
        <span className="text-[13px] font-medium text-[#FFFFFF]">
          {agentMap.get(row.task_id) || formatShortId(row.task_id)}
        </span>
      ),
    },
    {
      key: "tool",
      header: "Tool",
      render: (row) => (
        <code className="rounded bg-[#1A1A1A] px-1.5 py-0.5 font-mono text-[12px] text-[#A855F7]">
          {row.tool_name}
        </code>
      ),
    },
    {
      key: "args",
      header: "Arguments Preview",
      render: (row) => (
        <code className="line-clamp-1 max-w-xs font-mono text-[11px] text-[#A1A1AA]">
          {JSON.stringify(row.arguments_preview)}
        </code>
      ),
    },
    {
      key: "reason",
      header: "Policy Reason",
      render: (row) => (
        <span className="line-clamp-1 max-w-xs text-[12px] text-[#A1A1AA]">
          {row.reason}
        </span>
      ),
    },
    {
      key: "expires",
      header: "Expiration",
      render: (row) => (
        <span className="whitespace-nowrap text-[12px] text-[#A1A1AA]">
          {row.status === "PENDING"
            ? formatRelativeExpiry(row.expires_at)
            : formatTimestamp(row.expires_at)}
        </span>
      ),
    },
    {
      key: "status",
      header: "Status",
      render: (row) => <StatusBadge status={row.status} />,
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) => (
        <div
          className="flex items-center gap-2"
          onClick={(e) => e.stopPropagation()}
        >
          <button
            type="button"
            onClick={() => {
              setSelected(row);
              setDecisionNote("");
            }}
            className="rounded-md border border-[#292929] bg-[#1A1A1A] px-2.5 py-1 text-[12px] text-[#FFFFFF] hover:border-[#A855F7]/50"
          >
            Inspect
          </button>
          {row.status === "PENDING" && (
            <>
              <button
                type="button"
                aria-label={`Approve ${row.id}`}
                onClick={() => setPendingConfirm({ approval: row, action: "approve" })}
                className="inline-flex items-center gap-1 rounded-md border border-[#22C55E]/40 bg-[#22C55E]/15 px-2.5 py-1 text-[12px] font-medium text-[#22C55E] hover:bg-[#22C55E]/25"
              >
                <Check className="h-3.5 w-3.5" />
                Approve
              </button>
              <button
                type="button"
                aria-label={`Reject ${row.id}`}
                onClick={() => setPendingConfirm({ approval: row, action: "reject" })}
                className="inline-flex items-center gap-1 rounded-md border border-[#EF4444]/40 bg-[#EF4444]/15 px-2.5 py-1 text-[12px] font-medium text-[#EF4444] hover:bg-[#EF4444]/25"
              >
                <X className="h-3.5 w-3.5" />
                Reject
              </button>
            </>
          )}
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Human Approval Center"
        description="Review sensitive AI agent operations before execution."
      />

      {/* Cryptographic Binding Notice */}
      <div className="flex items-start gap-3 rounded-[10px] border border-[#A855F7]/30 bg-[#A855F7]/5 p-3.5 text-[12px] text-[#A1A1AA]">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#A855F7]" />
        <span>
          Every approval is cryptographically bound to the original <strong className="text-[#FFFFFF]">agent identity</strong>, <strong className="text-[#FFFFFF]">tool name</strong>, and <strong className="text-[#FFFFFF]">canonical arguments SHA-256 hash</strong>, expires after 10 minutes, and can be consumed only once.
        </span>
      </div>

      {/* Status Tabs */}
      <div className="flex flex-wrap gap-2 border-b border-[#292929] pb-3" role="tablist">
        {TABS.map((tab) => {
          const active = activeTab === tab.status;
          return (
            <button
              key={tab.status}
              type="button"
              role="tab"
              aria-selected={active}
              onClick={() => setActiveTab(tab.status)}
              className={`inline-flex items-center gap-2 rounded-lg border px-3 py-1.5 text-[12px] font-medium transition-colors ${
                active
                  ? "border-[#A855F7]/50 bg-[#A855F7]/10 text-[#FFFFFF]"
                  : "border-[#292929] bg-[#141414] text-[#A1A1AA] hover:text-[#FFFFFF]"
              }`}
            >
              <span>{tab.label}</span>
              <span className="rounded bg-[#1A1A1A] px-1.5 py-0.5 font-mono text-[11px] text-[#FFFFFF]">
                {counts[tab.status]}
              </span>
            </button>
          );
        })}
      </div>

      {approvalsQuery.error && (
        <ErrorState
          message={
            approvalsQuery.error instanceof Error
              ? approvalsQuery.error.message
              : "Failed to load approvals"
          }
          onRetry={() => void approvalsQuery.refetch()}
        />
      )}

      {approvalsQuery.isLoading ? (
        <LoadingSkeleton rows={5} />
      ) : (
        <DataTable
          columns={columns}
          rows={tabRows}
          rowKey={(row) => row.id}
          onRowClick={(row) => {
            setSelected(row);
            setDecisionNote("");
          }}
          emptyState={
            <EmptyState
              icon={<CheckSquare className="h-5 w-5" />}
              title={`No ${activeTab.toLowerCase()} approvals`}
              description="Operations governed by REQUIRE_APPROVAL policies will appear here when triggered."
            />
          }
        />
      )}

      {/* Immutable Approval Detail Drawer */}
      <DetailDrawer
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title="Approval Request Details"
        subtitle={selected?.id}
      >
        {selected && (
          <div className="space-y-4">
            <div className="flex items-center justify-between">
              <StatusBadge status={selected.status} />
              <CopyButton text={selected.id} label="Copy Approval ID" />
            </div>

            <dl className="space-y-3 rounded-lg border border-[#292929] bg-[#141414] p-4 text-[12px]">
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Agent Identity</dt>
                <dd className="text-right font-mono text-[#FFFFFF]">
                  {agentMap.get(selected.task_id) || selected.task_id}
                </dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Tool</dt>
                <dd className="font-mono text-[#A855F7]">{selected.tool_name}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Policy ID</dt>
                <dd className="font-mono text-[#FFFFFF]">{selected.policy_id || "—"}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Created</dt>
                <dd className="text-[#FFFFFF]">{formatTimestamp(selected.created_at)}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Expires</dt>
                <dd className="text-[#FFFFFF]">{formatTimestamp(selected.expires_at)}</dd>
              </div>
              {selected.decided_at && (
                <div className="flex justify-between gap-4">
                  <dt className="text-[#A1A1AA]">Decided</dt>
                  <dd className="text-[#FFFFFF]">
                    {formatTimestamp(selected.decided_at)} ({selected.decided_by || "admin"})
                  </dd>
                </div>
              )}
              {selected.used_at && (
                <div className="flex justify-between gap-4">
                  <dt className="text-[#A1A1AA]">Consumed At</dt>
                  <dd className="text-[#FFFFFF]">{formatTimestamp(selected.used_at)}</dd>
                </div>
              )}
            </dl>

            <div>
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                Policy Reason
              </p>
              <p className="rounded-lg border border-[#292929] bg-[#141414] p-3 text-[13px] text-[#FFFFFF]">
                {selected.reason}
              </p>
            </div>

            <div>
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                Canonical Arguments SHA-256 (Read-Only)
              </p>
              <code className="block break-all rounded-lg border border-[#292929] bg-[#080808] p-3 font-mono text-[11px] text-[#A1A1AA]">
                {selected.arguments_hash}
              </code>
            </div>

            <div>
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                Redacted Arguments Preview (Immutable)
              </p>
              <pre className="overflow-x-auto rounded-lg border border-[#292929] bg-[#080808] p-3 font-mono text-[12px] text-[#A855F7]">
                {JSON.stringify(selected.arguments_preview, null, 2)}
              </pre>
            </div>

            {selected.decision_note && (
              <div>
                <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                  Decision Note
                </p>
                <p className="rounded-lg border border-[#292929] bg-[#141414] p-3 text-[12px] text-[#FFFFFF]">
                  {selected.decision_note}
                </p>
              </div>
            )}

            {selected.status === "PENDING" && (
              <div className="space-y-3 border-t border-[#292929] pt-4">
                <div>
                  <label
                    htmlFor="approval-decision-note"
                    className="mb-1 block text-[12px] font-medium text-[#A1A1AA]"
                  >
                    Optional Review Note
                  </label>
                  <input
                    id="approval-decision-note"
                    type="text"
                    value={decisionNote}
                    onChange={(e) => setDecisionNote(e.target.value)}
                    placeholder="Reason for approval or rejection..."
                    className="h-9 w-full rounded-lg border border-[#292929] bg-[#141414] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
                  />
                </div>
                <div className="flex gap-2">
                  <button
                    type="button"
                    onClick={() =>
                      setPendingConfirm({ approval: selected, action: "approve" })
                    }
                    className="flex-1 rounded-lg bg-[#22C55E] px-4 py-2 text-[13px] font-semibold text-[#080808] hover:bg-[#22C55E]/90"
                  >
                    Approve Request
                  </button>
                  <button
                    type="button"
                    onClick={() =>
                      setPendingConfirm({ approval: selected, action: "reject" })
                    }
                    className="flex-1 rounded-lg bg-[#EF4444] px-4 py-2 text-[13px] font-semibold text-white hover:bg-[#EF4444]/90"
                  >
                    Reject Request
                  </button>
                </div>
              </div>
            )}
          </div>
        )}
      </DetailDrawer>

      <ConfirmDialog
        open={Boolean(pendingConfirm)}
        onClose={() => setPendingConfirm(null)}
        onConfirm={() =>
          pendingConfirm &&
          decisionMutation.mutate({
            id: pendingConfirm.approval.id,
            action: pendingConfirm.action,
            note: decisionNote.trim() || undefined,
          })
        }
        title={
          pendingConfirm?.action === "approve"
            ? "Confirm Tool Approval"
            : "Confirm Request Rejection"
        }
        message={
          pendingConfirm?.action === "approve"
            ? `Allow single-use execution of "${pendingConfirm.approval.tool_name}" with the exact bound arguments?`
            : `Permanently reject "${pendingConfirm?.approval.tool_name}"? The agent cannot use this approval ID.`
        }
        confirmLabel={
          pendingConfirm?.action === "approve" ? "Approve Execution" : "Reject Request"
        }
        tone={pendingConfirm?.action === "approve" ? "primary" : "danger"}
        isSubmitting={decisionMutation.isPending}
      />
    </div>
  );
}
