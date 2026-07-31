"use client";

import { useState } from "react";
import { RotateCcw } from "lucide-react";
import { STAGE_LABELS } from "@/lib/status";
import type { RunStatus, Stage } from "@/lib/types";

const STAGES: Stage[] = ["ingest", "research", "tailor", "draft"];

// A re-run invalidates its own stage and everything downstream, so the cost is stated before the
// action rather than discovered after it.
const IMPACT: Record<Stage, string> = {
  ingest: "replaces the parsed posting, research, resume, and answers",
  research: "replaces the research, resume, and answers",
  tailor: "replaces the resume and answers",
  draft: "replaces the answers",
};

export function StageRail({
  runStatus,
  currentStage,
  onRerun,
}: {
  runStatus: RunStatus;
  currentStage: Stage | null;
  onRerun: (stage: Stage) => Promise<void>;
}) {
  const [confirming, setConfirming] = useState<Stage | null>(null);
  const [busy, setBusy] = useState(false);
  const active = runStatus === "queued" || runStatus === "running";

  async function confirm(stage: Stage) {
    setBusy(true);
    try {
      await onRerun(stage);
      setConfirming(null);
    } finally {
      setBusy(false);
    }
  }

  return (
    <section
      aria-label="Pipeline stages"
      className="border-ink/20 border-y py-5"
    >
      <div className="grid gap-3 md:grid-cols-4">
        {STAGES.map((stage, index) => {
          const isCurrent = runStatus === "running" && currentStage === stage;
          return (
            <div key={stage} className="border-ink/15 grid gap-3 border-l pl-3">
              <div>
                <span className="text-muted-ink font-mono text-[0.65rem]">
                  0{index + 1}
                </span>
                <p className="mt-1 text-sm font-bold">{STAGE_LABELS[stage]}</p>
                {isCurrent && (
                  <p
                    className="text-rust mt-1 text-xs font-semibold"
                    aria-live="polite"
                  >
                    Running now
                  </p>
                )}
              </div>
              {confirming === stage ? (
                <div className="grid gap-2">
                  <p className="text-muted-ink text-xs leading-5">
                    This {IMPACT[stage]}. Earlier versions stay in history.
                  </p>
                  <div className="flex flex-wrap gap-2">
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => void confirm(stage)}
                      className="bg-ink text-paper min-h-11 px-3 text-xs font-bold"
                    >
                      Confirm {stage} rerun
                    </button>
                    <button
                      type="button"
                      onClick={() => setConfirming(null)}
                      className="min-h-11 px-2 text-xs"
                    >
                      Cancel
                    </button>
                  </div>
                </div>
              ) : (
                <button
                  type="button"
                  disabled={active}
                  onClick={() => setConfirming(stage)}
                  className="text-muted-ink hover:text-rust flex min-h-11 w-fit items-center gap-2 text-xs font-bold disabled:opacity-40"
                >
                  <RotateCcw className="size-3.5" aria-hidden="true" />
                  Rerun {stage}
                </button>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
