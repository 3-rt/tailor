import { STATUS_META } from "@/lib/status";
import type { BoardStatus } from "@/lib/types";

export function StatusChip({ status }: { status: BoardStatus }) {
  const meta = STATUS_META[status];
  return (
    <span className="inline-flex items-center gap-2 text-xs font-semibold">
      <span
        aria-hidden="true"
        className="size-2 rounded-full"
        style={{ backgroundColor: meta.tone }}
      />
      {meta.label}
    </span>
  );
}
