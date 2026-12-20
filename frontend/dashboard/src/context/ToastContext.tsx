import React, { createContext, useCallback, useContext, useState } from "react";
import { CheckCircle2, AlertTriangle, XCircle, Info, X } from "lucide-react";

export type ToastVariant = "success" | "error" | "warning" | "info";

interface ToastItem {
  id: string;
  title: string;
  message?: string;
  variant: ToastVariant;
}

interface ToastContextValue {
  showToast: (toast: Omit<ToastItem, "id">) => void;
}

const ToastContext = createContext<ToastContextValue | null>(null);

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const dismiss = useCallback((id: string) => {
    setToasts((prev) => prev.filter((item) => item.id !== id));
  }, []);

  const showToast = useCallback(
    (toast: Omit<ToastItem, "id">) => {
      const id = `${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
      setToasts((prev) => [...prev.slice(-3), { ...toast, id }]);
      window.setTimeout(() => dismiss(id), 4500);
    },
    [dismiss],
  );

  return (
    <ToastContext.Provider value={{ showToast }}>
      {children}
      <div
        aria-live="polite"
        className="fixed bottom-4 right-4 z-50 flex w-full max-w-sm flex-col gap-2 px-4 sm:px-0"
      >
        {toasts.map((toast) => (
          <ToastNotification key={toast.id} toast={toast} onClose={() => dismiss(toast.id)} />
        ))}
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  const ctx = useContext(ToastContext);
  if (!ctx) {
    throw new Error("useToast must be used inside ToastProvider");
  }
  return ctx;
}

function ToastNotification({
  toast,
  onClose,
}: {
  toast: ToastItem;
  onClose: () => void;
}) {
  const styles: Record<ToastVariant, { border: string; icon: React.ReactNode }> = {
    success: {
      border: "border-[#22C55E]/40",
      icon: <CheckCircle2 className="h-4 w-4 shrink-0 text-[#22C55E]" />,
    },
    error: {
      border: "border-[#EF4444]/40",
      icon: <XCircle className="h-4 w-4 shrink-0 text-[#EF4444]" />,
    },
    warning: {
      border: "border-[#F59E0B]/40",
      icon: <AlertTriangle className="h-4 w-4 shrink-0 text-[#F59E0B]" />,
    },
    info: {
      border: "border-[#A855F7]/40",
      icon: <Info className="h-4 w-4 shrink-0 text-[#A855F7]" />,
    },
  };

  const current = styles[toast.variant];

  return (
    <div
      role="status"
      className={`flex items-start gap-3 rounded-[10px] border bg-[#141414] p-3.5 shadow-lg ${current.border}`}
    >
      <div className="mt-0.5">{current.icon}</div>
      <div className="min-w-0 flex-1">
        <p className="text-[13px] font-medium text-[#FFFFFF]">{toast.title}</p>
        {toast.message && (
          <p className="mt-0.5 text-[12px] text-[#A1A1AA]">{toast.message}</p>
        )}
      </div>
      <button
        type="button"
        onClick={onClose}
        aria-label="Dismiss notification"
        className="rounded p-1 text-[#A1A1AA] hover:bg-[#1A1A1A] hover:text-[#FFFFFF]"
      >
        <X className="h-3.5 w-3.5" />
      </button>
    </div>
  );
}
