import { useState } from "react";
import { Link } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import {
  Activity,
  Bot,
  CheckCircle2,
  Clock,
  RefreshCw,
  ShieldAlert,
  ShieldCheck,
  ArrowRight,
} from "lucide-react";
import { useAuth, type EnvironmentName } from "../context/AuthContext";
import { fetchAgents } from "../services/agents";
import { fetchApprovals } from "../services/approvals";
import { fetchAuditLogs } from "../services/audit";
import { fetchPolicies } from "../services/policies";
import { formatRelativeExpiry, formatShortId, formatTimestamp } from "../utils/format";
import { ExecutionChart } from "../components/charts/ExecutionChart";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { MetricCard } from "../components/common/MetricCard";
import { ScopeChip, StatusBadge } from "../components/common/StatusBadge";
import {
  EmptyState,
  ErrorState,
  LoadingSkeleton,
} from "../components/common/UiPrimitives";
import { AdminAuthGate } from "../components/layout/AdminAuthGate";
import { PageHeader } from "../components/layout/PageHeader";
import type { AuditLogEntry } from "../types/api";

export function Overview() {
  const queryClient = useQueryClient();
  const [checklistDismissed, setChecklistDismissed] = useState(false);
  const {
    isAuthenticated,
    apiConfig,
    environment,
    setEnvironment,
    backendStatus,
    checkHealth,
  } = useAuth();

  const agentsQuery = useQuery({
    queryKey: ["agents", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchAgents(apiConfig),
    enabled: isAuthenticated,
  });

  const policiesQuery = useQuery({
    queryKey: ["policies", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchPolicies(apiConfig),
    enabled: isAuthenticated,
  });

  const approvalsQuery = useQuery({
    queryKey: ["approvals", "PENDING", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchApprovals(apiConfig, { status: "PENDING", limit: 50 }),
    enabled: isAuthenticated,
  });

  const auditQuery = useQuery({
    queryKey: ["audit-logs", "overview", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchAuditLogs(apiConfig, { limit: 200 }),
    enabled: isAuthenticated,
  });

  const handleRefresh = async () => {
    await checkHealth();
    await queryClient.invalidateQueries();
  };

  if (!isAuthenticated) {
    return (
      <div>
        <PageHeader
          title="Security Overview"
          description="Monitor agent activity, policy enforcement and security events across your AI infrastructure."
        />
        <AdminAuthGate />
      </div>
    );
  }

  const isLoading =
    agentsQuery.isLoading ||
    policiesQuery.isLoading ||
    approvalsQuery.isLoading ||
    auditQuery.isLoading;

  const firstError =
    agentsQuery.error ||
    policiesQuery.error ||
    approvalsQuery.error ||
    auditQuery.error;

  const agents = agentsQuery.data ?? [];
  const policies = policiesQuery.data ?? [];
  const pendingApprovals = approvalsQuery.data ?? [];
  const logs = auditQuery.data ?? [];

  const agentNameById = new Map(agents.map((a) => [a.task_id, a.name]));
  const activeAgents = agents.filter((a) => !a.is_revoked);
  const revokedAgents = agents.filter((a) => a.is_revoked);
  const blockedCount = logs.filter((l) => l.decision === "BLOCK").length;

  const recentColumns: DataColumn<AuditLogEntry>[] = [
    {
      key: "time",
      header: "Timestamp",
      render: (row) => (
        <span className="whitespace-nowrap font-mono text-[12px] text-[#A1A1AA]">
          {formatTimestamp(row.created_at)}
        </span>
      ),
    },
    {
      key: "agent",
      header: "Agent",
      render: (row) => (
        <span className="text-[13px] font-medium text-[#FFFFFF]">
          {row.task_id
            ? agentNameById.get(row.task_id) || formatShortId(row.task_id)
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
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Security Overview"
        description="Monitor agent activity, policy enforcement and security events across your AI infrastructure."
        actions={
          <>
            <select
              aria-label="Environment selector"
              value={environment}
              onChange={(e) => setEnvironment(e.target.value as EnvironmentName)}
              className="h-9 rounded-lg border border-[#292929] bg-[#141414] px-3 text-[12px] font-medium text-[#FFFFFF] outline-none focus:border-[#A855F7]"
            >
              <option value="Local">Env: Local</option>
              <option value="Staging">Env: Staging</option>
              <option value="Production">Env: Production</option>
            </select>
            <StatusBadge
              status={backendStatus}
              label={
                backendStatus === "connected"
                  ? "Gateway Online"
                  : backendStatus === "checking"
                    ? "Checking"
                    : "Disconnected"
              }
            />
            <button
              type="button"
              onClick={() => void handleRefresh()}
              className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#292929] bg-[#141414] px-3 text-[12px] font-medium text-[#FFFFFF] transition-colors hover:border-[#A855F7]/50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </>
        }
      />

      {firstError && (
        <ErrorState
          message={
            firstError instanceof Error ? firstError.message : "Failed to load overview telemetry"
          }
          onRetry={() => void handleRefresh()}
        />
      )}

      {isLoading ? (
        <LoadingSkeleton rows={6} />
      ) : (
        <>
          {/* Getting Started Checklist */}
          {!checklistDismissed && (
            <section className="rounded-[10px] border border-[#A855F7]/30 bg-[#141414] p-5">
              <div className="mb-3 flex items-center justify-between gap-2">
                <div>
                  <h2 className="text-[15px] font-semibold text-[#FFFFFF]">
                    Getting Started with CodeDNA
                  </h2>
                  <p className="text-[12px] text-[#A1A1AA]">
                    Complete these steps to register, govern, and monitor your first AI agent.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setChecklistDismissed(true)}
                  className="rounded-md border border-[#292929] bg-[#1A1A1A] px-2.5 py-1 text-[11px] text-[#A1A1AA] hover:text-[#FFFFFF]"
                >
                  Dismiss
                </button>
              </div>
              <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
                {[
                  {
                    label: "1. Create your first agent",
                    done: agents.length > 0,
                    to: "/agents",
                  },
                  {
                    label: "2. Configure permissions",
                    done: agents.some((a) => a.scopes.length > 0),
                    to: "/agents",
                  },
                  {
                    label: "3. Select a starter policy",
                    done: policies.length > 0,
                    to: "/policies",
                  },
                  {
                    label: "4. Connect & test agent",
                    done: agents.some((a) => Boolean(a.last_used_at)),
                    to: "/agents",
                  },
                  {
                    label: "5. View first audit event",
                    done: logs.length > 0,
                    to: "/audit-logs",
                  },
                ].map((step) => (
                  <Link
                    key={step.label}
                    to={step.to}
                    className={`flex items-center gap-2 rounded-lg border px-3 py-2.5 text-[12px] font-medium transition-colors ${
                      step.done
                        ? "border-[#22C55E]/30 bg-[#22C55E]/10 text-[#22C55E]"
                        : "border-[#292929] bg-[#1A1A1A] text-[#FFFFFF] hover:border-[#A855F7]/50"
                    }`}
                  >
                    <CheckCircle2 className="h-4 w-4 shrink-0" />
                    <span className="truncate">{step.label}</span>
                  </Link>
                ))}
              </div>
            </section>
          )}

          {/* 6 KPI Metric Cards */}
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6">
            <MetricCard
              label="Total Agents"
              value={agents.length}
              icon={<Bot className="h-4 w-4" />}
              tone="accent"
            />
            <MetricCard
              label="Active Agents"
              value={activeAgents.length}
              icon={<CheckCircle2 className="h-4 w-4" />}
              tone="success"
              subtitle={`${revokedAgents.length} revoked`}
            />
            <MetricCard
              label="Tool Executions"
              value={logs.length}
              icon={<Activity className="h-4 w-4" />}
              tone="default"
              subtitle="Audited events"
            />
            <MetricCard
              label="Blocked Requests"
              value={blockedCount}
              icon={<ShieldAlert className="h-4 w-4" />}
              tone="danger"
            />
            <MetricCard
              label="Pending Approvals"
              value={pendingApprovals.length}
              icon={<Clock className="h-4 w-4" />}
              tone="warning"
            />
            <MetricCard
              label="Total Policies"
              value={policies.length}
              icon={<ShieldCheck className="h-4 w-4" />}
              tone="accent"
              subtitle={`${policies.filter((p) => p.enabled).length} enabled`}
            />
          </div>

          {/* Chart + Pending Approvals */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-5 xl:col-span-2">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-[16px] font-semibold text-[#FFFFFF]">
                    Security Activity Timeline
                  </h2>
                  <p className="text-[12px] text-[#A1A1AA]">
                    Allowed, blocked, and approval-required requests grouped from live audit logs
                  </p>
                </div>
              </div>
              <ExecutionChart logs={logs} />
            </section>

            <section className="flex flex-col rounded-[10px] border border-[#292929] bg-[#141414] p-5">
              <div className="mb-4 flex items-center justify-between">
                <div>
                  <h2 className="text-[16px] font-semibold text-[#FFFFFF]">
                    Pending Approvals
                  </h2>
                  <p className="text-[12px] text-[#A1A1AA]">
                    Human review queue
                  </p>
                </div>
                <Link
                  to="/approvals"
                  className="inline-flex items-center gap-1 text-[12px] font-medium text-[#A855F7] hover:underline"
                >
                  Open Center <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>

              {pendingApprovals.length === 0 ? (
                <div className="flex flex-1 items-center">
                  <EmptyState
                    title="No pending approvals"
                    description="Requests matching REQUIRE_APPROVAL policies will pause here awaiting review."
                  />
                </div>
              ) : (
                <div className="space-y-2.5">
                  {pendingApprovals.slice(0, 4).map((item) => (
                    <Link
                      key={item.id}
                      to="/approvals"
                      className="block rounded-lg border border-[#292929] bg-[#1A1A1A] p-3 transition-colors hover:border-[#F59E0B]/50"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <code className="font-mono text-[12px] font-medium text-[#A855F7]">
                          {item.tool_name}
                        </code>
                        <StatusBadge status="PENDING" />
                      </div>
                      <p className="mt-1 truncate text-[12px] text-[#A1A1AA]">
                        {item.reason}
                      </p>
                      <div className="mt-2 flex items-center justify-between text-[11px] text-[#A1A1AA]">
                        <span>
                          Agent: {agentNameById.get(item.task_id) || formatShortId(item.task_id)}
                        </span>
                        <span className="text-[#F59E0B]">
                          {formatRelativeExpiry(item.expires_at)}
                        </span>
                      </div>
                    </Link>
                  ))}
                </div>
              )}
            </section>
          </div>

          {/* Recent Activity + Agent Activity Panel */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-3">
            <section className="space-y-3 xl:col-span-2">
              <div className="flex items-center justify-between">
                <h2 className="text-[16px] font-semibold text-[#FFFFFF]">
                  Recent Security Events
                </h2>
                <Link
                  to="/audit-logs"
                  className="inline-flex items-center gap-1 text-[12px] font-medium text-[#A855F7] hover:underline"
                >
                  Explore All <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <DataTable
                columns={recentColumns}
                rows={logs.slice(0, 8)}
                rowKey={(row) => row.id}
                emptyState={
                  <EmptyState
                    title="No audit events yet"
                    description="Authorized, blocked, and pending tool invocations appear here."
                  />
                }
              />
            </section>

            <section className="space-y-3">
              <div className="flex items-center justify-between">
                <h2 className="text-[16px] font-semibold text-[#FFFFFF]">
                  Agent Activity Panel
                </h2>
                <Link
                  to="/agents"
                  className="inline-flex items-center gap-1 text-[12px] font-medium text-[#A855F7] hover:underline"
                >
                  Manage <ArrowRight className="h-3.5 w-3.5" />
                </Link>
              </div>
              <div className="rounded-[10px] border border-[#292929] bg-[#141414] p-4">
                {agents.length === 0 ? (
                  <EmptyState
                    title="No agents registered"
                    description="Register your first AI agent to issue scoped credentials."
                    action={
                      <Link
                        to="/agents"
                        className="inline-flex rounded-lg bg-[#A855F7] px-3 py-1.5 text-[12px] font-semibold text-[#080808]"
                      >
                        Register Agent
                      </Link>
                    }
                  />
                ) : (
                  <div className="space-y-3">
                    {agents.slice(0, 6).map((agent) => (
                      <Link
                        key={agent.task_id}
                        to={`/agents/${agent.task_id}`}
                        className="block rounded-lg border border-[#292929] bg-[#1A1A1A] p-3 transition-colors hover:border-[#A855F7]/40"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="truncate text-[13px] font-medium text-[#FFFFFF]">
                            {agent.name}
                          </span>
                          <StatusBadge status={agent.is_revoked ? "REVOKED" : "ACTIVE"} />
                        </div>
                        <div className="mt-2 flex flex-wrap gap-1.5">
                          {agent.scopes.length > 0 ? (
                            agent.scopes.map((scope) => (
                              <ScopeChip key={scope} scope={scope} />
                            ))
                          ) : (
                            <span className="text-[11px] text-[#A1A1AA]">No scopes</span>
                          )}
                        </div>
                      </Link>
                    ))}
                  </div>
                )}
              </div>
            </section>
          </div>
        </>
      )}
    </div>
  );
}
