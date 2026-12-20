import React from "react";

interface MetricCardProps {
  label: string;
  value: number | string;
  icon: React.ReactNode;
  subtitle?: string;
  tone?: "default" | "accent" | "success" | "danger" | "warning";
}

const TONE_ICON_BG: Record<NonNullable<MetricCardProps["tone"]>, string> = {
  default: "bg-[#1A1A1A] text-[#A1A1AA] border-[#292929]",
  accent: "bg-[#A855F7]/10 text-[#A855F7] border-[#A855F7]/30",
  success: "bg-[#22C55E]/10 text-[#22C55E] border-[#22C55E]/30",
  danger: "bg-[#EF4444]/10 text-[#EF4444] border-[#EF4444]/30",
  warning: "bg-[#F59E0B]/10 text-[#F59E0B] border-[#F59E0B]/30",
};

export function MetricCard({
  label,
  value,
  icon,
  subtitle,
  tone = "default",
}: MetricCardProps) {
  return (
    <div className="rounded-[10px] border border-[#292929] bg-[#141414] p-4 transition-colors hover:border-[#A855F7]/40">
      <div className="flex items-start justify-between gap-3">
        <div>
          <p className="text-[12px] font-medium text-[#A1A1AA]">{label}</p>
          <p className="mt-2 text-[28px] font-semibold leading-none tracking-tight text-[#FFFFFF]">
            {value}
          </p>
          {subtitle && (
            <p className="mt-2 text-[11px] text-[#A1A1AA]">{subtitle}</p>
          )}
        </div>
        <div
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg border ${TONE_ICON_BG[tone]}`}
        >
          {icon}
        </div>
      </div>
    </div>
  );
}
