import { useState } from "react";
import { Cpu, Terminal, Webhook } from "lucide-react";
import { CopyButton } from "../common/UiPrimitives";

interface ConnectAgentPanelProps {
  baseUrl: string;
  taskId: string;
  accessToken?: string;
}

type TabKey = "sdk" | "mcp" | "rest";

export function ConnectAgentPanel({
  baseUrl,
  taskId,
  accessToken,
}: ConnectAgentPanelProps) {
  const [tab, setTab] = useState<TabKey>("sdk");
  const tokenValue = accessToken || "<YOUR_AGENT_TOKEN>";

  const sdkSnippet = `from codedna import CodeDNAClient

with CodeDNAClient(
    base_url="${baseUrl}",
    task_id="${taskId}",
    token="${tokenValue}",
) as client:
    status = client.test_connection("list_notes")
    print("Connection:", status)
    result = client.execute_tool("list_notes", {})
    print(result)`;

  const remoteMcpUrl =
    (import.meta.env.VITE_MCP_URL as string | undefined) || `${baseUrl}/mcp/`;

  const mcpSnippet = `// Option 1: Remote MCP (Streamable HTTP — Recommended)
// Endpoint: ${remoteMcpUrl}
{
  "mcpServers": {
    "codedna-remote": {
      "url": "${remoteMcpUrl}",
      "headers": {
        "Authorization": "Bearer ${tokenValue}"
      }
    }
  }
}

// Option 2: Local stdio MCP
{
  "mcpServers": {
    "codedna": {
      "command": "python",
      "args": ["-m", "app.mcp_server"],
      "env": {
        "CODEDNA_GATEWAY_URL": "${baseUrl}",
        "CODEDNA_TASK_ID": "${taskId}",
        "CODEDNA_TOKEN": "${tokenValue}",
        "CODEDNA_MCP_ENABLE_HTTP_FETCH": "false"
      }
    }
  }
}`;

  const restSnippet = `curl -X POST "${baseUrl}/tools/execute" \\
  -H "Content-Type: application/json" \\
  -H "x-codedna-token: ${tokenValue}" \\
  -d '{
    "task_id": "${taskId}",
    "tool_name": "list_notes",
    "arguments": {}
  }'`;

  const activeSnippet =
    tab === "sdk" ? sdkSnippet : tab === "mcp" ? mcpSnippet : restSnippet;

  return (
    <div className="space-y-3 rounded-lg border border-[#292929] bg-[#1A1A1A] p-3.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-1.5" role="tablist" aria-label="Integration methods">
          <button
            type="button"
            role="tab"
            aria-selected={tab === "sdk"}
            onClick={() => setTab("sdk")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[12px] font-medium ${
              tab === "sdk"
                ? "bg-[#A855F7]/15 text-[#A855F7] border border-[#A855F7]/40"
                : "text-[#A1A1AA] hover:text-[#FFFFFF]"
            }`}
          >
            <Terminal className="h-3.5 w-3.5" />
            Python SDK
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "mcp"}
            onClick={() => setTab("mcp")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[12px] font-medium ${
              tab === "mcp"
                ? "bg-[#A855F7]/15 text-[#A855F7] border border-[#A855F7]/40"
                : "text-[#A1A1AA] hover:text-[#FFFFFF]"
            }`}
          >
            <Cpu className="h-3.5 w-3.5" />
            MCP
          </button>
          <button
            type="button"
            role="tab"
            aria-selected={tab === "rest"}
            onClick={() => setTab("rest")}
            className={`inline-flex items-center gap-1.5 rounded-md px-2.5 py-1 text-[12px] font-medium ${
              tab === "rest"
                ? "bg-[#A855F7]/15 text-[#A855F7] border border-[#A855F7]/40"
                : "text-[#A1A1AA] hover:text-[#FFFFFF]"
            }`}
          >
            <Webhook className="h-3.5 w-3.5" />
            REST API
          </button>
        </div>
        <CopyButton text={activeSnippet} label="Copy Snippet" />
      </div>

      <pre className="overflow-x-auto rounded-md border border-[#292929] bg-[#080808] p-3 font-mono text-[11px] text-[#FFFFFF]">
        {activeSnippet}
      </pre>
    </div>
  );
}
