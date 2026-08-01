"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { STATUS_META } from "@/lib/status";
import { BOARD_STATUSES, type BoardStatus, type JobSummary } from "@/lib/types";
import { JobCard } from "@/components/job-card";
import { JobIntake } from "@/components/job-intake";

function useOverflow() {
  const [node, setNode] = useState<HTMLDivElement | null>(null);
  const ref = useCallback((element: HTMLDivElement | null) => {
    setNode(element);
  }, []);
  const [overflowing, setOverflowing] = useState(false);

  useEffect(() => {
    if (!node) return;
    const measure = () =>
      setOverflowing(node.scrollWidth - node.clientWidth > 1);
    measure();
    const observer = new ResizeObserver(measure);
    observer.observe(node);
    return () => observer.disconnect();
  }, [node]);

  return { ref, overflowing };
}

export function PipelineBoard() {
  // null means the first response has not arrived. Deriving the loading state from that keeps a
  // poll from blanking the board out from under someone reading it.
  const [jobs, setJobs] = useState<JobSummary[] | null>(null);
  const [filter, setFilter] = useState<BoardStatus>("drafted");
  const [error, setError] = useState<string | null>(null);
  const loading = jobs === null;
  const { ref: boardRef, overflowing } = useOverflow();

  const load = useCallback(async () => {
    try {
      setJobs(await api<JobSummary[]>("/jobs"));
      setError(null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      // A first fetch that failed has to stop reading as "still loading"; the error says why.
      setJobs((current) => current ?? []);
    }
  }, []);

  useEffect(() => {
    // The board is a polling client, so the first fetch has to start on mount. Every setState in
    // load() happens after an await, but the rule cannot see through the async boundary and treats
    // the call itself as a synchronous update.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load]);

  // Only an in-flight run can change on its own, so polling stops the moment the board is idle.
  const hasActive = (jobs ?? []).some(
    (job) => job.run_status === "queued" || job.run_status === "running",
  );
  useEffect(() => {
    if (!hasActive) return;
    const timer = window.setInterval(() => void load(), 2_000);
    return () => window.clearInterval(timer);
  }, [hasActive, load]);

  const grouped = useMemo(
    () =>
      Object.fromEntries(
        BOARD_STATUSES.map((status) => [
          status,
          (jobs ?? []).filter((job) => job.status === status),
        ]),
      ) as Record<BoardStatus, JobSummary[]>,
    [jobs],
  );

  async function move(id: string, status: BoardStatus) {
    const before = jobs;
    setJobs((current) =>
      (current ?? []).map((job) => (job.id === id ? { ...job, status } : job)),
    );
    try {
      const updated = await api<JobSummary>(`/jobs/${id}/status`, {
        method: "PATCH",
        body: JSON.stringify({ status }),
      });
      setJobs((current) =>
        (current ?? []).map((job) => (job.id === id ? updated : job)),
      );
    } catch (caught) {
      setJobs(before);
      setError(caught instanceof Error ? caught.message : String(caught));
    }
  }

  async function run(id: string) {
    setJobs((current) =>
      (current ?? []).map((job) =>
        job.id === id ? { ...job, run_status: "queued" } : job,
      ),
    );
    try {
      await api(`/jobs/${id}/run`, { method: "POST" });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
      await load();
    }
  }

  return (
    <main className="grid gap-8 px-[clamp(1rem,3vw,2.75rem)] py-[clamp(2rem,6vw,5rem)]">
      <header className="max-w-4xl">
        <p className="eyebrow">Seven-stage application ledger</p>
        <h1 className="font-heading mt-3 text-[clamp(2.6rem,6vw,5.5rem)] leading-[0.92] tracking-[-0.035em]">
          Application pipeline
        </h1>
        <p className="text-muted-ink mt-5 max-w-2xl text-sm leading-6">
          Research, tailor, review, and track every application without giving
          up the final decision.
        </p>
      </header>

      <JobIntake
        onCreated={(job) => setJobs((current) => [job, ...(current ?? [])])}
      />

      {error && (
        <p role="alert" className="text-destructive text-sm">
          {error}
        </p>
      )}
      {loading ? (
        <p aria-live="polite" className="text-muted-ink py-16 text-sm">
          Loading applications
        </p>
      ) : jobs.length === 0 ? (
        <section className="border-ink/20 max-w-xl border-l pl-5">
          <h2 className="font-heading text-3xl">Start with one real posting.</h2>
          <p className="text-muted-ink mt-3 text-sm leading-6">
            Save a URL or paste the posting, then explicitly run the four-stage
            pipeline.
          </p>
        </section>
      ) : (
        <>
          <label className="grid gap-2 md:hidden">
            <span className="eyebrow">Board stage</span>
            <select
              aria-label="Filter applications by status"
              value={filter}
              onChange={(event) => setFilter(event.target.value as BoardStatus)}
              className="bg-card border-rule min-h-11 border px-3 text-sm font-semibold"
            >
              {BOARD_STATUSES.map((status) => (
                <option key={status} value={status}>
                  {STATUS_META[status].label} ({grouped[status].length})
                </option>
              ))}
            </select>
          </label>
          <div className="relative hidden min-w-0 md:block">
            <div
              ref={boardRef}
              className="grid gap-3 overflow-x-auto pb-5 md:grid-cols-[repeat(7,minmax(17rem,1fr))]"
            >
              {BOARD_STATUSES.map((status) => (
                <BoardColumn
                  key={status}
                  status={status}
                  jobs={grouped[status]}
                  onMove={move}
                  onRun={run}
                />
              ))}
            </div>
            {overflowing && (
              <>
                <div
                  aria-hidden="true"
                  className="from-paper pointer-events-none absolute inset-y-0 right-0 w-16 bg-gradient-to-l to-transparent"
                />
                <p
                  data-testid="board-scroll-hint"
                  className="text-muted-ink mt-1 text-right text-xs"
                >
                  Scroll sideways for Submitted and Replied
                </p>
              </>
            )}
          </div>
          <div className="md:hidden">
            <BoardColumn
              status={filter}
              jobs={grouped[filter]}
              onMove={move}
              onRun={run}
            />
          </div>
        </>
      )}
    </main>
  );
}

function BoardColumn({
  status,
  jobs,
  onMove,
  onRun,
}: {
  status: BoardStatus;
  jobs: JobSummary[];
  onMove: (id: string, status: BoardStatus) => void;
  onRun: (id: string) => void;
}) {
  const meta = STATUS_META[status];
  return (
    <section aria-label={`${meta.label} applications`} className="min-w-0">
      <header className="border-ink/30 mb-3 flex items-baseline justify-between border-t-2 pt-3">
        <div className="flex items-baseline gap-2">
          <span className="text-muted-ink font-mono text-[0.65rem]">
            {meta.index}
          </span>
          <h2 className="text-sm font-bold">{meta.label}</h2>
        </div>
        <span className="text-muted-ink text-xs tabular-nums">
          {jobs.length}
        </span>
      </header>
      <div className="grid gap-3">
        {jobs.length === 0 ? (
          <p className="border-ink/15 text-muted-ink border border-dashed p-4 text-xs">
            No applications here.
          </p>
        ) : (
          jobs.map((job) => (
            <JobCard key={job.id} job={job} onMove={onMove} onRun={onRun} />
          ))
        )}
      </div>
    </section>
  );
}
