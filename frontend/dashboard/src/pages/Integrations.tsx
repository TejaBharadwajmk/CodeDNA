import { useQuery } from "@tanstack/react-query";
import { BookOpen, Cpu, Terminal, Webhook } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../context/AuthContext";
import { fetchTools } from "../services/audit";
import { CopyButton } from "../components/common/UiPrimitives";
import { StatusBadge } from "../components/common/StatusBadge";
import { PageHeader } from "../components/layout/PageHeader";

export function Integrations() {
  const { baseUrl, backendStatus, isAuthenticated, apiConfig } = useAuth();

  const toolsQuery = useQuery({
    queryKey: ["tools", apiConfig.baseUrl, isAuthenticated],
    queryFn: () => fetchTools(apiConfig),
    enabled: isAuthenticated,
  });

  const restSnippet = `curl -X POST "${baseUrl}/tools/execute" \\
  -H "Content-Type: application/json" \\
  -H "x-codedna-token: <AGENT_TOKEN>" \\
  -d '{
    "task_id": "<TASK_ID>",
    "tool_name": "list_notes",
    "arguments": {}
  }'`;

  const mcpSnippet = `{
  "mcpServers": {
    "codedna": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "env": {
        "CODEDNA_GATEWAY_URL": "${baseUrl}",
        "CODEDNA_TASK_ID": "<TASK_ID>",
        "CODEDNA_TOKEN": "<AGENT_TOKEN>",
        "CODEDNA_MCP_ENABLE_HTTP_FETCH": "false"
      }
    }
  }
}`;

  const sdkSnippet = `from codedna import CodeDNAClient, CodeDNAAuthorizationError

with CodeDNAClient(
    base_url="${baseUrl}",
    token="<AGENT_TOKEN>",
    timeout=10.0,
) as client:
    try:
        outcome = client.execute_tool(
            tool_name="create_note",
            arguments={"content": "Governed action"},
        )
        if outcome.decision == "PENDING_APPROVAL":
            print("Awaiting approval:", outcome.approval_id)
        else:
            print("Executed:", outcome.result)
    except CodeDNAAuthorizationError as exc:
        print("Blocked by policy/scope:", exc.message)`;

  return (
    <div className="space-y-6">
      <PageHeader
        title="Developer Integrations"
        description="Connect AI agents and applications to CodeDNA's security gateway."
        actions={
          <Link
            to="/documentation"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-[#292929] bg-[#141414] px-3.5 text-[12px] font-medium text-[#FFFFFF] hover:border-[#A855F7]/50"
          >
            <BookOpen className="h-3.5 w-3.5 text-[#A855F7]" />
            Architecture Docs
          </Link>
        }
      />

      {/* Live Gateway Status Strip */}
      <div className="flex flex-wrap items-center justify-between gap-4 rounded-[10px] border border-[#292929] bg-[#141414] p-4">
        <div>
          <p className="text-[13px] font-semibold text-[#FFFFFF]">
            Live Gateway Verification
          </p>
          <p className="mt-0.5 text-[12px] text-[#A1A1AA]">
            Endpoint: <code className="font-mono text-[#A855F7]">{baseUrl}</code>
            {isAuthenticated && toolsQuery.data
              ? ` • ${toolsQuery.data.length} registered tools discovered`
              : " • Unlock admin session in Settings to inspect registered tools"}
          </p>
        </div>
        <StatusBadge
          status={backendStatus}
          label={backendStatus === "connected" ? "Gateway Reachable" : backendStatus === "checking" ? "Checking" : "Gateway Offline"}
        />
      </div>

      {/* 1. REST API */}
      <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Webhook className="h-5 w-5 text-[#A855F7]" />
            <div>
              <h2 className="text-[16px] font-semibold text-[#FFFFFF]">REST API</h2>
              <p className="text-[12px] text-[#A1A1AA]">
                Direct HTTP tool execution via <code className="text-[#A855F7]">POST /tools/execute</code> authenticated with <code className="text-[#A855F7]">x-codedna-token</code>.
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <a
              href={`${baseUrl}/docs`}
              target="_blank"
              rel="noreferrer"
              className="rounded-md border border-[#292929] bg-[#1A1A1A] px-2.5 py-1 text-[12px] text-[#A855F7] hover:border-[#A855F7]/50"
            >
              OpenAPI /docs
            </a>
            <CopyButton text={restSnippet} label="Copy cURL" />
          </div>
        </div>
        <pre className="overflow-x-auto rounded-lg border border-[#292929] bg-[#080808] p-3.5 font-mono text-[12px] text-[#FFFFFF]">
          {restSnippet}
        </pre>
      </section>

      {/* 2. MCP Server */}
      <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Cpu className="h-5 w-5 text-[#A855F7]" />
            <div>
              <h2 className="text-[16px] font-semibold text-[#FFFFFF]">MCP Server (Stdio)</h2>
              <p className="text-[12px] text-[#A1A1AA]">
                Exposes registered tools (<code className="text-[#A855F7]">list_notes</code>, <code className="text-[#A855F7]">create_note</code>, <code className="text-[#A855F7]">query_database</code>) over Model Context Protocol using server-bound credentials.
              </p>
            </div>
          </div>
          <CopyButton text={mcpSnippet} label="Copy MCP Config" />
        </div>
        <pre className="overflow-x-auto rounded-lg border border-[#292929] bg-[#080808] p-3.5 font-mono text-[12px] text-[#FFFFFF]">
          {mcpSnippet}
        </pre>
      </section>

      {/* 3. Python SDK */}
      <section className="rounded-[10px] border border-[#292929] bg-[#141414] p-5 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2.5">
            <Terminal className="h-5 w-5 text-[#A855F7]" />
            <div>
              <h2 className="text-[16px] font-semibold text-[#FFFFFF]">Python SDK</h2>
              <p className="text-[12px] text-[#A1A1AA]">
                Typed HTTPX client (<code className="text-[#A855F7]">codedna.CodeDNAClient</code>) supporting tool execution, structured exceptions, and approval-required handling.
              </p>
            </div>
          </div>
          <CopyButton text={sdkSnippet} label="Copy Python" />
        </div>
        <pre className="overflow-x-auto rounded-lg border border-[#292929] bg-[#080808] p-3.5 font-mono text-[12px] text-[#FFFFFF]">
          {sdkSnippet}
        </pre>
      </section>
    </div>
  );
}
