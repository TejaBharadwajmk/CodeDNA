import React, { useState } from "react";
import { Search, Check, Copy, AlertTriangle, Inbox, X } from "lucide-react";

export function SearchInput({
  value,
  onChange,
  placeholder = "Search...",
  ariaLabel = "Search",
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  ariaLabel?: string;
}) {
  return (
    <div className="relative flex-1 min-w-[200px]">
      <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-[#A1A1AA]" />
      <input
        type="search"
        aria-label={ariaLabel}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        className="h-9 w-full rounded-lg border border-[#292929] bg-[#1A1A1A] pl-9 pr-3 text-[13px] text-[#FFFFFF] placeholder-[#A1A1AA]/60 outline-none transition-colors focus:border-[#A855F7]"
      />
    </div>
  );
}

export function FilterDropdown({
  value,
  onChange,
  options,
  ariaLabel,
}: {
  value: string;
  onChange: (value: string) => void;
  options: { label: string; value: string }[];
  ariaLabel: string;
}) {
  return (
    <select
      aria-label={ariaLabel}
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="h-9 rounded-lg border border-[#292929] bg-[#1A1A1A] px-3 text-[13px] text-[#FFFFFF] outline-none transition-colors focus:border-[#A855F7]"
    >
      {options.map((opt) => (
        <option key={opt.value} value={opt.value} className="bg-[#141414]">
          {opt.label}
        </option>
      ))}
    </select>
  );
}

export function CopyButton({
  text,
  label = "Copy",
}: {
  text: string;
  label?: string;
}) {
  const [copied, setCopied] = useState(false);

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(text);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard API may be unavailable in headless tests
    }
  };

  return (
    <button
      type="button"
      onClick={handleCopy}
      className="inline-flex items-center gap-1.5 rounded-md border border-[#292929] bg-[#1A1A1A] px-2.5 py-1 text-[12px] font-medium text-[#FFFFFF] transition-colors hover:border-[#A855F7]/60 hover:text-[#A855F7]"
    >
      {copied ? <Check className="h-3.5 w-3.5 text-[#22C55E]" /> : <Copy className="h-3.5 w-3.5" />}
      {copied ? "Copied" : label}
    </button>
  );
}

export function LoadingSkeleton({ rows = 4 }: { rows?: number }) {
  return (
    <div className="space-y-3 rounded-[10px] border border-[#292929] bg-[#141414] p-4">
      {Array.from({ length: rows }).map((_, idx) => (
        <div
          key={idx}
          className="h-10 w-full animate-pulse rounded-md bg-[#1A1A1A]"
        />
      ))}
    </div>
  );
}

export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description: string;
  action?: React.ReactNode;
  icon?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center rounded-[10px] border border-dashed border-[#292929] bg-[#141414]/60 px-6 py-10 text-center">
      <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-lg border border-[#292929] bg-[#1A1A1A] text-[#A1A1AA]">
        {icon || <Inbox className="h-5 w-5" />}
      </div>
      <h3 className="text-[15px] font-semibold text-[#FFFFFF]">{title}</h3>
      <p className="mt-1 max-w-md text-[13px] text-[#A1A1AA]">{description}</p>
      {action && <div className="mt-4">{action}</div>}
    </div>
  );
}

export function ErrorState({
  title = "Unable to load data",
  message,
  onRetry,
}: {
  title?: string;
  message: string;
  onRetry?: () => void;
}) {
  return (
    <div
      role="alert"
      className="flex flex-col items-start justify-between gap-4 rounded-[10px] border border-[#EF4444]/40 bg-[#EF4444]/10 p-4 sm:flex-row sm:items-center"
    >
      <div className="flex items-start gap-3">
        <AlertTriangle className="mt-0.5 h-5 w-5 shrink-0 text-[#EF4444]" />
        <div>
          <p className="text-[14px] font-semibold text-[#FFFFFF]">{title}</p>
          <p className="mt-0.5 text-[13px] text-[#A1A1AA]">{message}</p>
        </div>
      </div>
      {onRetry && (
        <button
          type="button"
          onClick={onRetry}
          className="shrink-0 rounded-lg border border-[#EF4444]/40 bg-[#141414] px-3 py-1.5 text-[12px] font-medium text-[#FFFFFF] hover:border-[#EF4444]"
        >
          Retry
        </button>
      )}
    </div>
  );
}

export function Modal({
  open,
  onClose,
  title,
  description,
  children,
  maxWidth = "max-w-lg",
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  description?: string;
  children: React.ReactNode;
  maxWidth?: string;
}) {
  if (!open) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={title}
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 p-4"
    >
      <div
        className={`w-full ${maxWidth} max-h-[90vh] overflow-y-auto rounded-[12px] border border-[#292929] bg-[#141414] shadow-2xl`}
      >
        <div className="flex items-start justify-between border-b border-[#292929] px-5 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-[#FFFFFF]">{title}</h2>
            {description && (
              <p className="mt-0.5 text-[12px] text-[#A1A1AA]">{description}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close dialog"
            className="rounded-md p-1 text-[#A1A1AA] hover:bg-[#1A1A1A] hover:text-[#FFFFFF]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="p-5">{children}</div>
      </div>
    </div>
  );
}

export function ConfirmDialog({
  open,
  onClose,
  onConfirm,
  title,
  message,
  confirmLabel = "Confirm",
  tone = "danger",
  isSubmitting = false,
}: {
  open: boolean;
  onClose: () => void;
  onConfirm: () => void;
  title: string;
  message: string;
  confirmLabel?: string;
  tone?: "danger" | "warning" | "primary";
  isSubmitting?: boolean;
}) {
  const btnClasses =
    tone === "danger"
      ? "bg-[#EF4444] hover:bg-[#EF4444]/90 text-white"
      : tone === "warning"
        ? "bg-[#F59E0B] hover:bg-[#F59E0B]/90 text-[#080808]"
        : "bg-[#A855F7] hover:bg-[#A855F7]/90 text-[#080808]";

  return (
    <Modal open={open} onClose={onClose} title={title} maxWidth="max-w-md">
      <p className="text-[13px] text-[#A1A1AA]">{message}</p>
      <div className="mt-5 flex justify-end gap-2">
        <button
          type="button"
          onClick={onClose}
          disabled={isSubmitting}
          className="rounded-lg border border-[#292929] bg-[#1A1A1A] px-3.5 py-2 text-[13px] font-medium text-[#FFFFFF] hover:border-[#A855F7]/40"
        >
          Cancel
        </button>
        <button
          type="button"
          onClick={onConfirm}
          disabled={isSubmitting}
          className={`rounded-lg px-3.5 py-2 text-[13px] font-semibold transition-colors disabled:opacity-50 ${btnClasses}`}
        >
          {isSubmitting ? "Processing..." : confirmLabel}
        </button>
      </div>
    </Modal>
  );
}

export function DetailDrawer({
  open,
  onClose,
  title,
  subtitle,
  children,
}: {
  open: boolean;
  onClose: () => void;
  title: string;
  subtitle?: string;
  children: React.ReactNode;
}) {
  if (!open) return null;

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-black/60" role="dialog" aria-modal="true" aria-label={title}>
      <div className="flex h-full w-full max-w-lg flex-col border-l border-[#292929] bg-[#0D0D0D] shadow-2xl">
        <div className="flex items-start justify-between border-b border-[#292929] px-5 py-4">
          <div>
            <h2 className="text-[16px] font-semibold text-[#FFFFFF]">{title}</h2>
            {subtitle && (
              <p className="mt-0.5 font-mono text-[11px] text-[#A1A1AA]">{subtitle}</p>
            )}
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close drawer"
            className="rounded-md p-1 text-[#A1A1AA] hover:bg-[#141414] hover:text-[#FFFFFF]"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        <div className="flex-1 overflow-y-auto p-5">{children}</div>
      </div>
    </div>
  );
}
