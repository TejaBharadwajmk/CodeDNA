export function formatTimestamp(iso: string | null | undefined): string {
  if (!iso) return "—";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return iso;
  return new Intl.DateTimeFormat("en-US", {
    month: "short",
    day: "2-digit",
    hour: "2-digit",
    minute: "2-digit",
    second: "2-digit",
    hour12: false,
  }).format(date);
}

export function formatShortId(id: string | null | undefined, chars = 8): string {
  if (!id) return "—";
  if (id === "*") return "* (All)";
  if (id.length <= chars + 4) return id;
  return `${id.slice(0, chars)}…`;
}

export function formatRelativeExpiry(iso: string): string {
  const target = new Date(iso).getTime();
  if (Number.isNaN(target)) return iso;
  const diffSec = Math.round((target - Date.now()) / 1000);
  if (diffSec <= 0) return "Expired";
  const mins = Math.floor(diffSec / 60);
  const secs = diffSec % 60;
  if (mins > 0) return `${mins}m ${secs}s left`;
  return `${secs}s left`;
}
