import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { RefreshCw, ScrollText } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { fetchAgents } from "../services/agents";
import { fetchAuditLogs, fetchTools } from "../services/audit";
import type { AuditLogEntry } from "../types/api";
import { formatShortId, formatTimestamp } from "../utils/format";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { StatusBadge } from "../components/common/StatusBadge";
import {
  DetailDrawer,
  EmptyState,
  ErrorState,
  FilterDropdown,
  LoadingSkeleton,
  SearchInput,
} from "../components/common/UiPrimitives";
import { AdminAuthGate } from "../components/layout/AdminAuthGate";
import { PageHeader } from "../components/layout/PageHeader";

export function AuditLogs() {
  const { isAuthenticated, apiConfig } = useAuth();

  const [search, setSearch] = useState("");
  const [taskId, setTaskId] = useState("");
  const [toolName, setToolName] = useState("");
  const [decision, setDecision] = useState("");
  const [dateFilter, setDateFilter] = useState("");
  const [selected, setSelected] = useState<AuditLogEntry | null>(null);

  const agentsQuery = useQuery({
    queryKey: ["agents", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchAgents(apiConfig),
    enabled: isAuthenticated,
  });

  const toolsQuery = useQuery({
    queryKey: ["tools", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchTools(apiConfig),
    enabled: isAuthenticated,
  });

  const dateFrom = dateFilter
    ? new Date(`${dateFilter}T00:00:00`).toISOString().replace("Z", "+00:00")
    : undefined;
  const dateTo = dateFilter
    ? new Date(`${dateFilter}T23:59:59.999`).toISOString().replace("Z", "+00:00")
    : undefined;

  const logsQuery = useQuery({
    queryKey: [
      "audit-logs",
      apiConfig.baseUrl,
      isAuthenticated,
      taskId,
      toolName,
      decision,
      search,
      dateFilter,
    ],
    queryFn: () =>
      fetchAuditLogs(apiConfig, {
        limit: 200,
        task_id: taskId || undefined,
        tool_name: toolName || undefined,
        decision: decision || undefined,
        search: search.trim() || undefined,
        date_from: dateFrom,
        date_to: dateTo,
      }),
    enabled: isAuthenticated,
  });

  if (!isAuthenticated) {
    return (
      <div>
        <PageHeader
          title="Security Audit Logs"
          description="Investigate every governed tool execution and security decision."
        />
        <AdminAuthGate />
      </div>
    );
  }

  const agents = agentsQuery.data ?? [];
  const tools = toolsQuery.data ?? [];
  const logs = logsQuery.data ?? [];
  const agentMap = new Map(agents.map((a) => [a.task_id, a.name]));

  const columns: DataColumn<AuditLogEntry>[] = [
    {
      key: "timestamp",
      header: "Timestamp",
      render: (row) => (
        <span className="whitespace-nowrap font-mono text-[12px] text-[#A1A1AA]">
          {formatTimestamp(row.created_at)}
        </span>
      ),
    },
    {
      key: "agent",
      header: "Agent / Task",
      render: (row) => (
        <span className="text-[13px] font-medium text-[#FFFFFF]">
          {row.task_id
            ? agentMap.get(row.task_id) || formatShortId(row.task_id)
            : "Unknown"}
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
      key: "decision",
      header: "Decision",
      render: (row) => <StatusBadge status={row.decision} />,
    },
    {
      key: "reason",
      header: "Reason",
      render: (row) => (
        <span className="line-clamp-1 max-w-xs text-[12px] text-[#A1A1AA]">
          {row.reason}
        </span>
      ),
    },
    {
      key: "policy",
      header: "Policy ID",
      render: (row) => (
        <code className="font-mono text-[11px] text-[#A1A1AA]">
          {formatShortId(row.policy_id)}
        </code>
      ),
    },
    {
      key: "approval",
      header: "Approval ID",
      render: (row) => (
        <code className="font-mono text-[11px] text-[#A1A1AA]">
          {formatShortId(row.approval_id)}
        </code>
      ),
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        title="Security Audit Logs"
        description="Investigate every governed tool execution and security decision."
        actions={
          <button
            type="button"
            onClick={() => void logsQuery.refetch()}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#292929] bg-[#141414] px-3 text-[12px] font-medium text-[#FFFFFF] hover:border-[#A855F7]/50"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Refresh
          </button>
        }
      />

      {/* Server-side Filters */}
      <div className="flex flex-wrap items-center gap-3">
        <SearchInput
          value={search}
          onChange={setSearch}
          placeholder="Search reason, tool, task, policy, or approval ID..."
          ariaLabel="Search audit logs"
        />
        <FilterDropdown
          ariaLabel="Filter by agent"
          value={taskId}
          onChange={setTaskId}
          options={[
            { label: "All Agents", value: "" },
            ...agents.map((a) => ({
              label: `${a.name} (${formatShortId(a.task_id)})`,
              value: a.task_id,
            })),
          ]}
        />
        <FilterDropdown
          ariaLabel="Filter by tool"
          value={toolName}
          onChange={setToolName}
          options={[
            { label: "All Tools", value: "" },
            ...tools.map((t) => ({ label: t.name, value: t.name })),
          ]}
        />
        <FilterDropdown
          ariaLabel="Filter by decision"
          value={decision}
          onChange={setDecision}
          options={[
            { label: "All Decisions", value: "" },
            { label: "ALLOW", value: "ALLOW" },
            { label: "BLOCK", value: "BLOCK" },
            { label: "PENDING_APPROVAL", value: "PENDING_APPROVAL" },
          ]}
        />
        <input
          type="date"
          aria-label="Filter by date"
          value={dateFilter}
          onChange={(e) => setDateFilter(e.target.value)}
          className="h-9 rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[12px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
        />
      </div>

      {logsQuery.error && (
        <ErrorState
          message={
            logsQuery.error instanceof Error
              ? logsQuery.error.message
              : "Failed to load audit logs"
          }
          onRetry={() => void logsQuery.refetch()}
        />
      )}

      {logsQuery.isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : (
        <DataTable
          columns={columns}
          rows={logs}
          rowKey={(row) => row.id}
          onRowClick={setSelected}
          emptyState={
            <EmptyState
              icon={<ScrollText className="h-5 w-5" />}
              title="No matching audit events"
              description="Adjust filters or execute tools through the gateway to generate audit records."
            />
          }
        />
      )}

      <DetailDrawer
        open={Boolean(selected)}
        onClose={() => setSelected(null)}
        title="Security Event Details"
        subtitle={selected ? `Event #${selected.id}` : undefined}
      >
        {selected && (
          <div className="space-y-4">
            <StatusBadge status={selected.decision} />

            <dl className="space-y-3 rounded-lg border border-[#292929] bg-[#141414] p-4 text-[12px]">
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Event ID</dt>
                <dd className="font-mono text-[#FFFFFF]">{selected.id}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Timestamp</dt>
                <dd className="text-[#FFFFFF]">{formatTimestamp(selected.created_at)}</dd>
              </div>
              <div className="flex justify-between gap-4">
                <dt className="text-[#A1A1AA]">Agent / Task</dt>
                <dd className="text-right font-mono text-[#FFFFFF]">
                  {selected.task_id
                    ? `${agentMap.get(selected.task_id) || "Agent"} (${selected.task_id})`
                    : "Unknown"}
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
                <dt className="text-[#A1A1AA]">Approval ID</dt>
                <dd className="font-mono text-[#FFFFFF]">{selected.approval_id || "—"}</dd>
              </div>
            </dl>

            <div>
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                Decision Reason
              </p>
              <p className="rounded-lg border border-[#292929] bg-[#141414] p-3 text-[13px] text-[#FFFFFF]">
                {selected.reason}
              </p>
            </div>

            <div>
              <p className="mb-1 text-[11px] font-semibold uppercase tracking-wider text-[#A1A1AA]">
                Redacted Arguments Preview
              </p>
              <pre className="overflow-x-auto rounded-lg border border-[#292929] bg-[#080808] p-3 font-mono text-[12px] text-[#A855F7]">
                {selected.arguments_preview !== null && selected.arguments_preview !== undefined
                  ? JSON.stringify(selected.arguments_preview, null, 2)
                  : "{}"}
              </pre>
            </div>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
}
