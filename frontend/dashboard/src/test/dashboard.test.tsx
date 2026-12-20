import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { createAppQueryClient } from "../app/App";
import { AppRoutes } from "../app/router";
import { AuthProvider } from "../context/AuthContext";
import { ToastProvider } from "../context/ToastContext";

interface MockState {
  authenticated: boolean;
  tasks: Array<{
    task_id: string;
    name: string;
    scopes: string[];
    created_at: string;
    is_revoked: boolean;
  }>;
  policies: Array<{
    id: string;
    name: string;
    task_id: string;
    tool_name: string;
    decision: "ALLOW" | "DENY" | "REQUIRE_APPROVAL";
    enabled: boolean;
    priority: number;
    reason: string;
    conditions: Record<string, unknown>;
    created_at: string;
    updated_at: string;
  }>;
  approvals: Array<{
    id: string;
    task_id: string;
    tool_name: string;
    arguments_hash: string;
    arguments_preview: Record<string, unknown>;
    policy_id: string | null;
    reason: string;
    status: "PENDING" | "APPROVED" | "REJECTED" | "EXPIRED" | "CONSUMED";
    created_at: string;
    expires_at: string;
    decided_at: string | null;
    decided_by: string | null;
    decision_note: string | null;
    used_at: string | null;
  }>;
}

function jsonResponse(data: unknown, status = 200): Response {
  return new Response(JSON.stringify(data), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

function createMockFetch(state: MockState) {
  const sessionPayload = {
    user: {
      id: "user-1",
      email: "alex@acme.io",
      full_name: "Alex Rivera",
      email_verified: false,
      created_at: "2026-12-18T01:00:00+00:00",
    },
    active_workspace_id: "ws-1",
    workspaces: [
      {
        id: "ws-1",
        name: "Acme Workspace",
        slug: "acme-workspace",
        role: "OWNER",
        owner_user_id: "user-1",
        created_at: "2026-12-18T01:00:00+00:00",
      },
    ],
    csrf_token: "csrf-123",
  };

  return vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = new URL(typeof input === "string" ? input : input.toString());
    const path = url.pathname;
    const method = (init?.method || "GET").toUpperCase();

    if (path === "/health") {
      return jsonResponse({ status: "healthy", service: "CodeDNA Gateway" });
    }
    if (path === "/auth/me") {
      return state.authenticated
        ? jsonResponse(sessionPayload)
        : jsonResponse({ detail: "Authentication required" }, 401);
    }
    if (path === "/auth/refresh") {
      return jsonResponse({ detail: "Missing refresh session" }, 401);
    }
    if (path === "/auth/login" && method === "POST") {
      const body = JSON.parse(String(init?.body || "{}")) as { password?: string };
      if (body.password !== "StrongPass123!") {
        return jsonResponse({ detail: "Invalid email or password" }, 401);
      }
      state.authenticated = true;
      return jsonResponse(sessionPayload);
    }
    if (path === "/auth/register" && method === "POST") {
      state.authenticated = true;
      return jsonResponse(sessionPayload, 201);
    }

    if (!state.authenticated) {
      return jsonResponse({ detail: "Authentication required" }, 401);
    }

    if (path === "/tools") {
      return jsonResponse({
        count: 2,
        tools: [
          { name: "list_notes", required_scope: "notes:read", description: "List notes" },
          { name: "create_note", required_scope: "notes:write", description: "Create note" },
        ],
      });
    }
    if (path === "/tasks" && method === "GET") {
      return jsonResponse({ count: state.tasks.length, tasks: state.tasks });
    }
    if (path === "/tasks" && method === "POST") {
      const body = JSON.parse(String(init?.body || "{}")) as { name: string; scopes: string[] };
      const taskId = `task-${state.tasks.length + 1}`;
      state.tasks.push({
        task_id: taskId,
        name: body.name,
        scopes: body.scopes,
        created_at: "2026-12-18T01:00:00+00:00",
        is_revoked: false,
      });
      return jsonResponse({
        task_id: taskId,
        name: body.name,
        access_token: "one-time-token-secret-xyz",
        scopes: body.scopes,
      });
    }
    if (path === "/policies" && method === "GET") {
      return jsonResponse({ count: state.policies.length, policies: state.policies });
    }
    if (path === "/policies" && method === "POST") {
      const body = JSON.parse(String(init?.body || "{}")) as MockState["policies"][number];
      const created = {
        ...body,
        id: `pol-${state.policies.length + 1}`,
        created_at: "2026-12-18T01:00:00+00:00",
        updated_at: "2026-12-18T01:00:00+00:00",
      };
      state.policies.push(created);
      return jsonResponse(created, 201);
    }
    if (path === "/approvals" && method === "GET") {
      const status = url.searchParams.get("status");
      const filtered = status ? state.approvals.filter((a) => a.status === status) : state.approvals;
      return jsonResponse({ count: filtered.length, approvals: filtered });
    }
    if (path.endsWith("/approve") && method === "POST") {
      const id = path.split("/")[2];
      const target = state.approvals.find((a) => a.id === id);
      if (!target) return jsonResponse({ detail: "Not found" }, 404);
      target.status = "APPROVED";
      return jsonResponse(target);
    }
    if (path === "/audit-logs") {
      return jsonResponse({ count: 0, logs: [] });
    }
    return jsonResponse({ detail: `Unhandled ${method} ${path}` }, 404);
  });
}

function renderDashboard(initialRoute = "/") {
  const queryClient = createAppQueryClient();
  return render(
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <ToastProvider>
          <MemoryRouter initialEntries={[initialRoute]}>
            <AppRoutes />
          </MemoryRouter>
        </ToastProvider>
      </AuthProvider>
    </QueryClientProvider>,
  );
}

describe("CodeDNA SaaS Dashboard", () => {
  let state: MockState;

  beforeEach(() => {
    state = { authenticated: false, tasks: [], policies: [], approvals: [] };
    vi.stubGlobal("fetch", createMockFetch(state));
  });

  it("redirects unauthenticated visitors to Landing and rejects invalid login", async () => {
    const user = userEvent.setup();
    renderDashboard("/");

    expect(await screen.findByText("Secure Every Agent. Govern Every Action.")).toBeInTheDocument();
    await user.click(screen.getByRole("link", { name: "Sign in" }));

    await user.type(await screen.findByLabelText("Work Email"), "alex@acme.io");
    await user.type(screen.getByLabelText("Password"), "WrongPass!");
    await user.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => {
      expect(screen.getByRole("alert")).toHaveTextContent("Invalid email or password");
    });
  });

  it("signs up, shows empty states, and navigates across workspace pages", async () => {
    const user = userEvent.setup();
    renderDashboard("/signup");

    await user.type(await screen.findByLabelText("Full Name"), "Alex Rivera");
    await user.type(screen.getByLabelText("Work Email"), "alex@acme.io");
    await user.type(screen.getByLabelText(/Password/i), "StrongPass123!");
    await user.click(screen.getByRole("button", { name: "Create Account" }));

    expect(await screen.findByText("Total Agents", {}, { timeout: 5000 })).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Agents" }));
    expect(await screen.findByRole("heading", { name: "Agent Management" })).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Policies" }));
    expect(await screen.findByRole("heading", { name: "Policy Management" })).toBeInTheDocument();

    await user.click(screen.getByRole("link", { name: "Settings" }));
    expect(await screen.findByRole("heading", { name: "Account & Workspace Settings" })).toBeInTheDocument();
  }, 15000);

  it("creates an agent and displays one-time token", async () => {
    state.authenticated = true;
    const user = userEvent.setup();
    renderDashboard("/agents");

    const registerBtns = await screen.findAllByRole("button", { name: /Register Agent/i });
    await user.click(registerBtns[0]);
    await user.type(screen.getByLabelText("Agent Name"), "demo-researcher");
    await user.click(screen.getByRole("button", { name: "Create Agent" }));

    await waitFor(() => {
      expect(screen.getByText("one-time-token-secret-xyz")).toBeInTheDocument();
    });
  });

  it("approves a pending request in Approval Center", async () => {
    state.authenticated = true;
    state.approvals.push({
      id: "appr-1",
      task_id: "task-1",
      tool_name: "create_note",
      arguments_hash: "abc123",
      arguments_preview: { content: "deploy note" },
      policy_id: "pol-1",
      reason: "Needs human signoff",
      status: "PENDING",
      created_at: "2026-12-18T01:00:00+00:00",
      expires_at: "2026-12-18T01:10:00+00:00",
      decided_at: null,
      decided_by: null,
      decision_note: null,
      used_at: null,
    });

    const user = userEvent.setup();
    renderDashboard("/approvals");

    await user.click(await screen.findByRole("button", { name: "Approve appr-1" }));
    await user.click(screen.getByRole("button", { name: "Approve Execution" }));

    await waitFor(() => {
      expect(state.approvals[0].status).toBe("APPROVED");
    });
  });
});
