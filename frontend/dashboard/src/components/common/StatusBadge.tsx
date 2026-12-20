type BadgeTone =
  | "ALLOW"
  | "ACTIVE"
  | "APPROVED"
  | "CONNECTED"
  | "ENABLED"
  | "BLOCK"
  | "DENY"
  | "REVOKED"
  | "REJECTED"
  | "DISCONNECTED"
  | "PENDING_APPROVAL"
  | "REQUIRE_APPROVAL"
  | "PENDING"
  | "CHECKING"
  | "EXPIRED"
  | "CONSUMED"
  | "DISABLED"
  | string;

const TONE_MAP: Record<string, string> = {
  ALLOW: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",
  ACTIVE: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",
  APPROVED: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",
  CONNECTED: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",
  ENABLED: "bg-[#22C55E]/15 text-[#22C55E] border-[#22C55E]/30",

  BLOCK: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/30",
  DENY: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/30",
  REVOKED: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/30",
  REJECTED: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/30",
  DISCONNECTED: "bg-[#EF4444]/15 text-[#EF4444] border-[#EF4444]/30",

  PENDING_APPROVAL: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30",
  REQUIRE_APPROVAL: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30",
  PENDING: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30",
  CHECKING: "bg-[#F59E0B]/15 text-[#F59E0B] border-[#F59E0B]/30",

  CONSUMED: "bg-[#A855F7]/15 text-[#A855F7] border-[#A855F7]/30",
  EXPIRED: "bg-[#A1A1AA]/15 text-[#A1A1AA] border-[#292929]",
  DISABLED: "bg-[#A1A1AA]/15 text-[#A1A1AA] border-[#292929]",
};

export function StatusBadge({
  status,
  label,
}: {
  status: BadgeTone;
  label?: string;
}) {
  const key = status.toUpperCase();
  const classes =
    TONE_MAP[key] || "bg-[#1A1A1A] text-[#A1A1AA] border-[#292929]";

  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium tracking-wide ${classes}`}
    >
      <span className="h-1.5 w-1.5 rounded-full bg-current" />
      {label || status}
    </span>
  );
}

export function ScopeChip({ scope }: { scope: string }) {
  return (
    <span className="inline-flex items-center rounded border border-[#292929] bg-[#1A1A1A] px-1.5 py-0.5 font-mono text-[11px] text-[#D8B4FE]">
      {scope}
    </span>
  );
}
