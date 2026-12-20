import React, { useMemo, useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Edit2, Plus, ShieldCheck, Trash2 } from "lucide-react";
import { useAuth } from "../context/AuthContext";
import { useToast } from "../context/ToastContext";
import { fetchAgents } from "../services/agents";
import { fetchTools } from "../services/audit";
import {
  createPolicy,
  deletePolicy,
  fetchPolicies,
  updatePolicy,
} from "../services/policies";
import type {
  PolicyConditions,
  PolicyCreateInput,
  PolicyDecision,
  PolicyRecord,
} from "../types/api";
import { formatShortId } from "../utils/format";
import { DataTable, type DataColumn } from "../components/common/DataTable";
import { StatusBadge } from "../components/common/StatusBadge";
import {
  ConfirmDialog,
  EmptyState,
  ErrorState,
  LoadingSkeleton,
  Modal,
} from "../components/common/UiPrimitives";
import { AdminAuthGate } from "../components/layout/AdminAuthGate";
import { PageHeader } from "../components/layout/PageHeader";

interface PolicyFormState {
  name: string;
  task_id: string;
  tool_name: string;
  decision: PolicyDecision;
  priority: number;
  reason: string;
  enabled: boolean;
  containsKey: string;
  containsValue: string;
  regexKey: string;
  regexValue: string;
  equalsKey: string;
  equalsValue: string;
  maxLenKey: string;
  maxLenValue: string;
  allowedDomains: string;
  blockedDomains: string;
}

const INITIAL_FORM: PolicyFormState = {
  name: "",
  task_id: "*",
  tool_name: "list_notes",
  decision: "ALLOW",
  priority: 100,
  reason: "",
  enabled: true,
  containsKey: "",
  containsValue: "",
  regexKey: "",
  regexValue: "",
  equalsKey: "",
  equalsValue: "",
  maxLenKey: "",
  maxLenValue: "",
  allowedDomains: "",
  blockedDomains: "",
};

function buildConditionsFromForm(form: PolicyFormState): PolicyConditions {
  const conditions: PolicyConditions = {};
  if (form.containsKey.trim() && form.containsValue.trim()) {
    conditions.argument_contains = {
      [form.containsKey.trim()]: form.containsValue.trim(),
    };
  }
  if (form.regexKey.trim() && form.regexValue.trim()) {
    conditions.argument_regex = {
      [form.regexKey.trim()]: form.regexValue.trim(),
    };
  }
  if (form.equalsKey.trim() && form.equalsValue.trim()) {
    conditions.argument_equals = {
      [form.equalsKey.trim()]: form.equalsValue.trim(),
    };
  }
  if (form.maxLenKey.trim() && form.maxLenValue.trim()) {
    const parsed = Number(form.maxLenValue);
    if (!Number.isNaN(parsed) && parsed >= 0) {
      conditions.max_length = { [form.maxLenKey.trim()]: parsed };
    }
  }
  if (form.allowedDomains.trim()) {
    conditions.allowed_domains = form.allowedDomains
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }
  if (form.blockedDomains.trim()) {
    conditions.blocked_domains = form.blockedDomains
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
  }
  return conditions;
}

function formFromPolicy(policy: PolicyRecord): PolicyFormState {
  const [containsKey = "", containsValue = ""] = Object.entries(
    policy.conditions.argument_contains ?? {},
  )[0] || [];
  const [regexKey = "", regexValue = ""] = Object.entries(
    policy.conditions.argument_regex ?? {},
  )[0] || [];
  const [equalsKey = "", equalsValRaw = ""] = Object.entries(
    policy.conditions.argument_equals ?? {},
  )[0] || [];
  const [maxLenKey = "", maxLenRaw = ""] = Object.entries(
    policy.conditions.max_length ?? {},
  )[0] || [];

  return {
    name: policy.name,
    task_id: policy.task_id,
    tool_name: policy.tool_name,
    decision: policy.decision,
    priority: policy.priority,
    reason: policy.reason,
    enabled: policy.enabled,
    containsKey,
    containsValue: String(containsValue),
    regexKey,
    regexValue: String(regexValue),
    equalsKey,
    equalsValue: equalsValRaw === "" ? "" : String(equalsValRaw),
    maxLenKey,
    maxLenValue: maxLenRaw === "" ? "" : String(maxLenRaw),
    allowedDomains: (policy.conditions.allowed_domains ?? []).join(", "),
    blockedDomains: (policy.conditions.blocked_domains ?? []).join(", "),
  };
}

export function Policies() {
  const { isAuthenticated, apiConfig } = useAuth();
  const { showToast } = useToast();
  const queryClient = useQueryClient();

  const [modalOpen, setModalOpen] = useState(false);
  const [editingPolicy, setEditingPolicy] = useState<PolicyRecord | null>(null);
  const [form, setForm] = useState<PolicyFormState>(INITIAL_FORM);
  const [formError, setFormError] = useState<string | null>(null);
  const [deleteTarget, setDeleteTarget] = useState<PolicyRecord | null>(null);

  const policiesQuery = useQuery({
    queryKey: ["policies", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchPolicies(apiConfig),
    enabled: isAuthenticated,
  });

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

  const createMutation = useMutation({
    mutationFn: (payload: PolicyCreateInput) => createPolicy(apiConfig, payload),
    onSuccess: (created) => {
      setModalOpen(false);
      void queryClient.invalidateQueries({ queryKey: ["policies"] });
      showToast({
        variant: "success",
        title: "Policy created",
        message: `${created.name} (${created.decision}) is active.`,
      });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Failed to create policy");
    },
  });

  const updateMutation = useMutation({
    mutationFn: ({ id, payload }: { id: string; payload: Partial<PolicyCreateInput> }) =>
      updatePolicy(apiConfig, id, payload),
    onSuccess: (updated) => {
      setModalOpen(false);
      setEditingPolicy(null);
      void queryClient.invalidateQueries({ queryKey: ["policies"] });
      showToast({
        variant: "success",
        title: "Policy updated",
        message: `${updated.name} saved.`,
      });
    },
    onError: (err) => {
      setFormError(err instanceof Error ? err.message : "Failed to update policy");
    },
  });

  const deleteMutation = useMutation({
    mutationFn: (id: string) => deletePolicy(apiConfig, id),
    onSuccess: () => {
      setDeleteTarget(null);
      void queryClient.invalidateQueries({ queryKey: ["policies"] });
      showToast({ variant: "warning", title: "Policy deleted" });
    },
    onError: (err) => {
      showToast({
        variant: "error",
        title: "Delete failed",
        message: err instanceof Error ? err.message : "Could not delete policy",
      });
    },
  });

  const previewConditions = useMemo(() => buildConditionsFromForm(form), [form]);

  if (!isAuthenticated) {
    return (
      <div>
        <PageHeader
          title="Policy Management"
          description="Define which agents can execute which tools and under what conditions."
        />
        <AdminAuthGate />
      </div>
    );
  }

  const agents = agentsQuery.data ?? [];
  const tools = toolsQuery.data ?? [];
  const policies = policiesQuery.data ?? [];
  const agentMap = new Map(agents.map((a) => [a.task_id, a.name]));

  const openCreateModal = () => {
    setEditingPolicy(null);
    setForm({
      ...INITIAL_FORM,
      tool_name: tools[0]?.name || "list_notes",
    });
    setFormError(null);
    setModalOpen(true);
  };

  const openEditModal = (policy: PolicyRecord) => {
    setEditingPolicy(policy);
    setForm(formFromPolicy(policy));
    setFormError(null);
    setModalOpen(true);
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (!form.name.trim() || !form.reason.trim()) {
      setFormError("Policy name and reason are required");
      return;
    }
    const payload: PolicyCreateInput = {
      name: form.name.trim(),
      task_id: form.task_id.trim() || "*",
      tool_name: form.tool_name.trim(),
      decision: form.decision,
      priority: Number(form.priority) || 100,
      reason: form.reason.trim(),
      enabled: form.enabled,
      conditions: previewConditions,
    };

    if (editingPolicy) {
      updateMutation.mutate({ id: editingPolicy.id, payload });
    } else {
      createMutation.mutate(payload);
    }
  };

  const columns: DataColumn<PolicyRecord>[] = [
    {
      key: "name",
      header: "Policy Name",
      render: (row) => (
        <div>
          <p className="font-medium text-[#FFFFFF]">{row.name}</p>
          <p className="text-[11px] text-[#A1A1AA]">{row.reason}</p>
        </div>
      ),
    },
    {
      key: "task_id",
      header: "Agent / Task",
      render: (row) => (
        <span className="font-mono text-[12px] text-[#A1A1AA]">
          {row.task_id === "*"
            ? "* (All Agents)"
            : agentMap.get(row.task_id) || formatShortId(row.task_id)}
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
      key: "priority",
      header: "Priority",
      render: (row) => (
        <span className="font-mono text-[12px] text-[#FFFFFF]">{row.priority}</span>
      ),
    },
    {
      key: "enabled",
      header: "Status",
      render: (row) => (
        <button
          type="button"
          onClick={() =>
            updateMutation.mutate({
              id: row.id,
              payload: { enabled: !row.enabled },
            })
          }
          title="Click to toggle policy enabled state"
        >
          <StatusBadge status={row.enabled ? "ENABLED" : "DISABLED"} />
        </button>
      ),
    },
    {
      key: "actions",
      header: "Actions",
      render: (row) => (
        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={() => openEditModal(row)}
            aria-label={`Edit ${row.name}`}
            className="inline-flex items-center gap-1 rounded-md border border-[#292929] bg-[#1A1A1A] px-2.5 py-1 text-[12px] text-[#FFFFFF] hover:border-[#A855F7]/50"
          >
            <Edit2 className="h-3.5 w-3.5" />
            Edit
          </button>
          <button
            type="button"
            onClick={() => setDeleteTarget(row)}
            aria-label={`Delete ${row.name}`}
            className="inline-flex items-center gap-1 rounded-md border border-[#EF4444]/40 bg-[#EF4444]/10 px-2.5 py-1 text-[12px] text-[#EF4444] hover:bg-[#EF4444]/20"
          >
            <Trash2 className="h-3.5 w-3.5" />
          </button>
        </div>
      ),
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        title="Policy Management"
        description="Define which agents can execute which tools and under what conditions."
        actions={
          <button
            type="button"
            onClick={openCreateModal}
            className="inline-flex h-9 items-center gap-1.5 rounded-lg bg-[#A855F7] px-3.5 text-[13px] font-semibold text-[#080808] transition-colors hover:bg-[#A855F7]/90"
          >
            <Plus className="h-4 w-4" />
            Create Policy
          </button>
        }
      />

      {/* Policy Precedence Panel */}
      <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-4">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <h2 className="text-[14px] font-semibold text-[#FFFFFF]">
              Zero-Trust Evaluation Precedence
            </h2>
            <p className="mt-0.5 text-[12px] text-[#A1A1AA]">
              Scope authorization runs before policy evaluation. Policies can never grant scopes an agent lacks, and unmatched requests default to DENY.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[12px] font-semibold">
            <StatusBadge status="DENY" />
            <span className="text-[#A1A1AA]">&gt;</span>
            <StatusBadge status="REQUIRE_APPROVAL" />
            <span className="text-[#A1A1AA]">&gt;</span>
            <StatusBadge status="ALLOW" />
            <span className="text-[#A1A1AA]">&gt;</span>
            <StatusBadge status="DENY" label="DEFAULT DENY" />
          </div>
        </div>
      </section>

      {/* Starter Policy Presets */}
      <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-4">
        <div className="mb-3">
          <h2 className="text-[14px] font-semibold text-[#FFFFFF]">
            Starter Policy Presets
          </h2>
          <p className="text-[12px] text-[#A1A1AA]">
            Quickly apply a baseline policy. Presets only apply to tools permitted by each agent&apos;s assigned scopes.
          </p>
        </div>
        <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
          <div className="flex flex-col justify-between rounded-lg border border-[#292929] bg-[#1A1A1A] p-3.5">
            <div>
              <p className="text-[13px] font-semibold text-[#22C55E]">Read-Only Access</p>
              <p className="mt-1 text-[12px] text-[#A1A1AA]">
                Allows <code className="text-[#A855F7]">list_notes</code> for agents with <code className="text-[#A855F7]">notes:read</code>. All write tools remain blocked.
              </p>
            </div>
            <button
              type="button"
              onClick={() =>
                createMutation.mutate({
                  name: "Starter: Read-Only Notes",
                  task_id: "*",
                  tool_name: "list_notes",
                  decision: "ALLOW",
                  priority: 100,
                  reason: "Starter preset: allow read-only list_notes",
                  enabled: true,
                  conditions: {},
                })
              }
              className="mt-3 rounded-md border border-[#22C55E]/40 bg-[#22C55E]/10 px-3 py-1.5 text-[12px] font-medium text-[#22C55E] hover:bg-[#22C55E]/20"
            >
              Apply Read-Only Preset
            </button>
          </div>

          <div className="flex flex-col justify-between rounded-lg border border-[#292929] bg-[#1A1A1A] p-3.5">
            <div>
              <p className="text-[13px] font-semibold text-[#F59E0B]">Approval Required for Writes</p>
              <p className="mt-1 text-[12px] text-[#A1A1AA]">
                Pauses <code className="text-[#A855F7]">create_note</code> for human review in Approval Center before execution.
              </p>
            </div>
            <button
              type="button"
              onClick={() =>
                createMutation.mutate({
                  name: "Starter: Approve Note Writes",
                  task_id: "*",
                  tool_name: "create_note",
                  decision: "REQUIRE_APPROVAL",
                  priority: 50,
                  reason: "Starter preset: human approval required for writes",
                  enabled: true,
                  conditions: {},
                })
              }
              className="mt-3 rounded-md border border-[#F59E0B]/40 bg-[#F59E0B]/10 px-3 py-1.5 text-[12px] font-medium text-[#F59E0B] hover:bg-[#F59E0B]/20"
            >
              Apply Approval Preset
            </button>
          </div>

          <div className="flex flex-col justify-between rounded-lg border border-[#292929] bg-[#1A1A1A] p-3.5">
            <div>
              <p className="text-[13px] font-semibold text-[#EF4444]">Strict Default Deny</p>
              <p className="mt-1 text-[12px] text-[#A1A1AA]">
                Baseline Zero-Trust posture: every tool call is blocked unless explicitly allowed by an enabled policy.
              </p>
            </div>
            <span className="mt-3 inline-block text-center rounded-md border border-[#292929] bg-[#141414] px-3 py-1.5 text-[12px] text-[#A1A1AA]">
              Active by Default
            </span>
          </div>
        </div>
      </section>

      {policiesQuery.error && (
        <ErrorState
          message={
            policiesQuery.error instanceof Error
              ? policiesQuery.error.message
              : "Failed to load policies"
          }
          onRetry={() => void policiesQuery.refetch()}
        />
      )}

      {policiesQuery.isLoading ? (
        <LoadingSkeleton rows={5} />
      ) : (
        <DataTable
          columns={columns}
          rows={policies}
          rowKey={(row) => row.id}
          emptyState={
            <EmptyState
              icon={<ShieldCheck className="h-5 w-5" />}
              title="No policies configured (Default Deny active)"
              description="All tool calls are currently blocked by Zero-Trust default deny. Create an ALLOW or REQUIRE_APPROVAL policy to permit governed operations."
              action={
                <button
                  type="button"
                  onClick={openCreateModal}
                  className="rounded-lg bg-[#A855F7] px-3.5 py-2 text-[12px] font-semibold text-[#080808]"
                >
                  + Create Policy
                </button>
              }
            />
          }
        />
      )}

      {/* Create/Edit Policy Modal */}
      <Modal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title={editingPolicy ? "Edit Policy" : "Create Security Policy"}
        description="Rules match enabled policies for (task_id, tool_name, conditions)."
        maxWidth="max-w-2xl"
      >
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
            <div>
              <label htmlFor="policy-name" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
                Policy Name
              </label>
              <input
                id="policy-name"
                type="text"
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="e.g. Require approval for production notes"
                required
                className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
              />
            </div>

            <div>
              <label htmlFor="policy-task" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
                Target Agent / Task
              </label>
              <select
                id="policy-task"
                value={form.task_id}
                onChange={(e) => setForm({ ...form, task_id: e.target.value })}
                className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
              >
                <option value="*">* (All Agents)</option>
                {agents.map((a) => (
                  <option key={a.task_id} value={a.task_id}>
                    {a.name} ({formatShortId(a.task_id)})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="policy-tool" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
                Target Tool
              </label>
              <select
                id="policy-tool"
                value={form.tool_name}
                onChange={(e) => setForm({ ...form, tool_name: e.target.value })}
                className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
              >
                <option value="*">* (All Tools)</option>
                {tools.map((t) => (
                  <option key={t.name} value={t.name}>
                    {t.name} ({t.required_scope})
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="policy-decision" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
                Decision
              </label>
              <select
                id="policy-decision"
                value={form.decision}
                onChange={(e) =>
                  setForm({ ...form, decision: e.target.value as PolicyDecision })
                }
                className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
              >
                <option value="ALLOW">ALLOW</option>
                <option value="REQUIRE_APPROVAL">REQUIRE_APPROVAL</option>
                <option value="DENY">DENY</option>
              </select>
            </div>

            <div>
              <label htmlFor="policy-priority" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
                Priority (lower runs first within tier)
              </label>
              <input
                id="policy-priority"
                type="number"
                min={0}
                max={10000}
                value={form.priority}
                onChange={(e) => setForm({ ...form, priority: Number(e.target.value) })}
                className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
              />
            </div>

            <div className="flex items-end pb-1.5">
              <label className="flex cursor-pointer items-center gap-2 text-[13px] text-[#FFFFFF]">
                <input
                  type="checkbox"
                  checked={form.enabled}
                  onChange={(e) => setForm({ ...form, enabled: e.target.checked })}
                  className="accent-[#A855F7]"
                />
                Policy Enabled
              </label>
            </div>
          </div>

          <div>
            <label htmlFor="policy-reason" className="mb-1.5 block text-[12px] font-medium text-[#A1A1AA]">
              Reason (shown in audit logs &amp; approval requests)
            </label>
            <input
              id="policy-reason"
              type="text"
              value={form.reason}
              onChange={(e) => setForm({ ...form, reason: e.target.value })}
              placeholder="e.g. Human approval required for note writes"
              required
              className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none focus:border-[#A855F7]"
            />
          </div>

          {/* Structured PolicyConditions editor */}
          <div className="space-y-3 rounded-lg border border-[#292929] bg-[#1A1A1A] p-3.5">
            <p className="text-[12px] font-semibold text-[#FFFFFF]">
              Optional Argument Conditions (PolicyConditions schema)
            </p>
            <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
              <input
                type="text"
                aria-label="argument_contains key"
                value={form.containsKey}
                onChange={(e) => setForm({ ...form, containsKey: e.target.value })}
                placeholder="contains arg key (e.g. content)"
                className="h-8 rounded border border-[#292929] bg-[#141414] px-2.5 text-[12px] text-[#FFFFFF]"
              />
              <input
                type="text"
                aria-label="argument_contains value"
                value={form.containsValue}
                onChange={(e) => setForm({ ...form, containsValue: e.target.value })}
                placeholder="contains substring (e.g. prod)"
                className="h-8 rounded border border-[#292929] bg-[#141414] px-2.5 text-[12px] text-[#FFFFFF]"
              />
              <input
                type="text"
                aria-label="argument_regex key"
                value={form.regexKey}
                onChange={(e) => setForm({ ...form, regexKey: e.target.value })}
                placeholder="regex arg key (e.g. query)"
                className="h-8 rounded border border-[#292929] bg-[#141414] px-2.5 text-[12px] text-[#FFFFFF]"
              />
              <input
                type="text"
                aria-label="argument_regex pattern"
                value={form.regexValue}
                onChange={(e) => setForm({ ...form, regexValue: e.target.value })}
                placeholder="regex pattern (e.g. secret|token)"
                className="h-8 rounded border border-[#292929] bg-[#141414] px-2.5 text-[12px] text-[#FFFFFF]"
              />
              <input
                type="text"
                aria-label="allowed_domains"
                value={form.allowedDomains}
                onChange={(e) => setForm({ ...form, allowedDomains: e.target.value })}
                placeholder="allowed_domains (comma-separated)"
                className="h-8 rounded border border-[#292929] bg-[#141414] px-2.5 text-[12px] text-[#FFFFFF]"
              />
              <input
                type="text"
                aria-label="blocked_domains"
                value={form.blockedDomains}
                onChange={(e) => setForm({ ...form, blockedDomains: e.target.value })}
                placeholder="blocked_domains (comma-separated)"
                className="h-8 rounded border border-[#292929] bg-[#141414] px-2.5 text-[12px] text-[#FFFFFF]"
              />
            </div>

            <div>
              <p className="mb-1 text-[11px] text-[#A1A1AA]">Conditions JSON Preview</p>
              <pre className="overflow-x-auto rounded border border-[#292929] bg-[#080808] p-2 font-mono text-[11px] text-[#A855F7]">
                {JSON.stringify(previewConditions, null, 2)}
              </pre>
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
              onClick={() => setModalOpen(false)}
              className="rounded-lg border border-[#292929] bg-[#1A1A1A] px-3.5 py-2 text-[13px] font-medium text-[#FFFFFF]"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={createMutation.isPending || updateMutation.isPending}
              className="rounded-lg bg-[#A855F7] px-4 py-2 text-[13px] font-semibold text-[#080808] disabled:opacity-50"
            >
              {editingPolicy ? "Save Changes" : "Create Policy"}
            </button>
          </div>
        </form>
      </Modal>

      <ConfirmDialog
        open={Boolean(deleteTarget)}
        onClose={() => setDeleteTarget(null)}
        onConfirm={() => deleteTarget && deleteMutation.mutate(deleteTarget.id)}
        title="Delete Security Policy"
        message={`Delete policy "${deleteTarget?.name}"? Requests relying on this rule will fall back to remaining policies or default DENY.`}
        confirmLabel="Delete Policy"
        tone="danger"
        isSubmitting={deleteMutation.isPending}
      />
    </div>
  );
}
