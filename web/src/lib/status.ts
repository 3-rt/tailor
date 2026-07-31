import type { BoardStatus, RunStatus, Stage } from "@/lib/types";

export const STATUS_META: Record<
  BoardStatus,
  { label: string; index: string; tone: string }
> = {
  saved: { label: "Saved", index: "01", tone: "var(--status-saved)" },
  researched: {
    label: "Researched",
    index: "02",
    tone: "var(--status-researched)",
  },
  drafted: { label: "Drafted", index: "03", tone: "var(--status-drafted)" },
  in_review: {
    label: "In review",
    index: "04",
    tone: "var(--status-review)",
  },
  ready: { label: "Ready", index: "05", tone: "var(--status-ready)" },
  submitted: {
    label: "Submitted",
    index: "06",
    tone: "var(--status-submitted)",
  },
  replied: { label: "Replied", index: "07", tone: "var(--status-replied)" },
};

export const STAGE_LABELS: Record<Stage, string> = {
  ingest: "Parsing posting",
  research: "Researching company",
  tailor: "Tailoring resume",
  draft: "Drafting answers",
};

export function runLabel(
  status: RunStatus,
  stage: Stage | null,
): string | null {
  if (status === "queued") return "Queued";
  if (status === "running" && stage) return STAGE_LABELS[stage];
  if (status === "running") return "Starting";
  if (status === "failed") return stage ? `Failed in ${stage}` : "Run failed";
  return null;
}
