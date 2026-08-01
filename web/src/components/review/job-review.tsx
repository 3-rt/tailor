"use client";

import Link from "next/link";
import { ArrowLeft } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { STATUS_META, runLabel } from "@/lib/status";
import {
  BOARD_STATUSES,
  type BoardStatus,
  type JobSummary,
  type Memory,
  type ResearchBrief,
  type ReviewPayload,
  type Stage,
} from "@/lib/types";
import { StageRail } from "@/components/review/stage-rail";
import { ResearchBriefView } from "@/components/review/research-brief";
import { ResumeReview } from "@/components/review/resume-review";
import { AnswerEditor } from "@/components/review/answer-editor";
import { MemoryPanel } from "@/components/review/memory-panel";
import { ProfileFacts } from "@/components/review/profile-facts";

export function JobReview({ jobId }: { jobId: string }) {
  const [review, setReview] = useState<ReviewPayload | null>(null);
  const [memories, setMemories] = useState<Memory[]>([]);
  const [error, setError] = useState<string | null>(null);

  const addMemory = useCallback((memory: Memory) => {
    setMemories((current) => [
      memory,
      ...current.filter((item) => item.id !== memory.id),
    ]);
  }, []);

  const load = useCallback(async () => {
    try {
      const [nextReview, nextMemories] = await Promise.all([
        api<ReviewPayload>(`/jobs/${jobId}/review`),
        api<Memory[]>("/memories"),
      ]);
      setReview(nextReview);
      setMemories(nextMemories);
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }, [jobId]);

  useEffect(() => {
    // Every setState in load() happens after an await, but the rule cannot see through the async
    // boundary and treats the mount-time fetch as a synchronous update.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  const active =
    review?.job.run_status === "queued" || review?.job.run_status === "running";
  useEffect(() => {
    if (!active) return;
    const timer = window.setInterval(() => void load(), 2_000);
    return () => window.clearInterval(timer);
  }, [active, load]);

  async function move(status: BoardStatus) {
    if (!review) return;
    const updated = await api<JobSummary>(`/jobs/${jobId}/status`, {
      method: "PATCH",
      body: JSON.stringify({ status }),
    });
    setReview({ ...review, job: updated });
  }

  async function rerun(stage: Stage) {
    await api(`/jobs/${jobId}/rerun`, {
      method: "POST",
      body: JSON.stringify({ stage }),
    });
    await load();
  }

  async function deactivateMemory(id: string) {
    await api(`/memories/${id}`, { method: "DELETE" });
    setMemories((current) => current.filter((memory) => memory.id !== id));
  }

  async function saveBrief(brief: ResearchBrief) {
    const saved = await api<ResearchBrief>(`/jobs/${jobId}/brief`, {
      method: "PATCH",
      body: JSON.stringify(brief),
    });
    setReview((current) =>
      current === null ? current : { ...current, brief: saved },
    );
  }

  if (error) {
    return (
      <main className="px-[clamp(1rem,3vw,2.75rem)] py-12">
        <p role="alert" className="text-destructive">
          {error}
        </p>
      </main>
    );
  }
  if (!review) {
    return (
      <main
        className="text-muted-ink px-[clamp(1rem,3vw,2.75rem)] py-12 text-sm"
        aria-live="polite"
      >
        Loading review
      </main>
    );
  }

  const progress = runLabel(review.job.run_status, review.job.current_stage);
  return (
    <main className="grid gap-12 px-[clamp(1rem,3vw,2.75rem)] py-[clamp(2rem,5vw,4.5rem)]">
      <header className="grid gap-6">
        <Link
          href="/"
          className="hover:text-rust flex min-h-11 w-fit items-center gap-2 text-sm font-bold"
        >
          <ArrowLeft className="size-4" aria-hidden="true" />
          Pipeline
        </Link>
        <div className="grid gap-5 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
          <div>
            <p className="eyebrow">{review.job.company ?? "Unparsed posting"}</p>
            <h1 className="font-heading mt-3 max-w-5xl text-[clamp(2.7rem,6vw,5.8rem)] leading-[0.9] tracking-[-0.04em]">
              {review.job.role ?? "Role pending parse"}
            </h1>
            {progress && (
              <p className="text-rust mt-4 text-sm font-bold" aria-live="polite">
                {progress}
              </p>
            )}
          </div>
          <label className="grid gap-2">
            <span className="eyebrow">Application stage</span>
            <select
              aria-label="Application stage"
              value={review.job.status}
              disabled={Boolean(active)}
              onChange={(event) => void move(event.target.value as BoardStatus)}
              className="bg-card border-rule min-h-11 border px-3 text-sm font-bold"
            >
              {BOARD_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {STATUS_META[status].label}
                </option>
              ))}
            </select>
          </label>
        </div>
      </header>

      <StageRail
        runStatus={review.job.run_status}
        currentStage={review.job.current_stage}
        onRerun={rerun}
      />

      {review.brief ? (
        <ResearchBriefView brief={review.brief} onSave={saveBrief} />
      ) : (
        <p className="text-muted-ink text-sm">Research has not run yet.</p>
      )}

      {review.resume ? (
        <ResumeReview jobId={jobId} resume={review.resume} />
      ) : (
        <p className="text-muted-ink text-sm">
          A tailored resume is not available yet.
        </p>
      )}

      <section className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="grid content-start gap-10">
          <header>
            <p className="eyebrow">Human review gate</p>
            <h2 className="font-heading mt-2 text-4xl">Application answers</h2>
          </header>
          {review.drafts.length === 0 ? (
            <p className="text-muted-ink text-sm">
              This posting has no application questions.
            </p>
          ) : (
            review.drafts.map((draft) => (
              <AnswerEditor key={draft.id} draft={draft} onMemory={addMemory} />
            ))
          )}
        </div>
        <div className="xl:sticky xl:top-24 xl:self-start">
          <div className="grid gap-10">
            <MemoryPanel memories={memories} onDeactivate={deactivateMemory} />
            <ProfileFacts />
          </div>
        </div>
      </section>
    </main>
  );
}
