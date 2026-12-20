import { useMemo } from "react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BarChart3 } from "lucide-react";
import type { AuditLogEntry } from "../../types/api";
import { EmptyState } from "../common/UiPrimitives";

interface BucketPoint {
  bucket: string;
  allow: number;
  block: number;
  pending: number;
}

export function ExecutionChart({ logs }: { logs: AuditLogEntry[] }) {
  const data = useMemo<BucketPoint[]>(() => {
    if (logs.length === 0) return [];

    const map = new Map<string, BucketPoint>();
    const chronological = [...logs].reverse();

    for (const log of chronological) {
      const d = new Date(log.created_at);
      if (Number.isNaN(d.getTime())) continue;
      // Group by HH:MM minute bucket so live demos show real granular progression
      const label = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
      const existing = map.get(label) || {
        bucket: label,
        allow: 0,
        block: 0,
        pending: 0,
      };
      if (log.decision === "ALLOW") existing.allow += 1;
      else if (log.decision === "BLOCK") existing.block += 1;
      else if (log.decision === "PENDING_APPROVAL") existing.pending += 1;
      map.set(label, existing);
    }

    return Array.from(map.values()).slice(-15);
  }, [logs]);

  if (data.length === 0) {
    return (
      <EmptyState
        icon={<BarChart3 className="h-5 w-5" />}
        title="No security activity recorded yet"
        description="Execute tools through the REST API, MCP server, or Python SDK to populate real-time decision telemetry."
      />
    );
  }

  return (
    <div className="h-[260px] w-full">
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 0 }}>
          <CartesianGrid stroke="#292929" strokeDasharray="3 3" vertical={false} />
          <XAxis
            dataKey="bucket"
            tick={{ fill: "#A1A1AA", fontSize: 11 }}
            axisLine={{ stroke: "#292929" }}
            tickLine={false}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: "#A1A1AA", fontSize: 11 }}
            axisLine={{ stroke: "#292929" }}
            tickLine={false}
          />
          <Tooltip
            contentStyle={{
              backgroundColor: "#141414",
              borderColor: "#292929",
              borderRadius: "8px",
              fontSize: "12px",
              color: "#FFFFFF",
            }}
          />
          <Legend wrapperStyle={{ fontSize: "12px", color: "#A1A1AA" }} />
          <Bar dataKey="allow" name="Allowed" stackId="a" fill="#22C55E" radius={[0, 0, 0, 0]} />
          <Bar dataKey="pending" name="Approval Required" stackId="a" fill="#F59E0B" />
          <Bar dataKey="block" name="Blocked" stackId="a" fill="#EF4444" radius={[4, 4, 0, 0]} />
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
