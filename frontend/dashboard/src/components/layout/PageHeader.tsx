import React from "react";

interface PageHeaderProps {
  title: string;
  description: string;
  actions?: React.ReactNode;
}

export function PageHeader({ title, description, actions }: PageHeaderProps) {
  return (
    <div className="mb-6 flex flex-col gap-4 border-b border-[#292929] pb-5 sm:flex-row sm:items-center sm:justify-between">
      <div>
        <h1 className="text-[24px] font-semibold tracking-tight text-[#FFFFFF] sm:text-[26px]">
          {title}
        </h1>
        <p className="mt-1 text-[13px] text-[#A1A1AA]">{description}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
