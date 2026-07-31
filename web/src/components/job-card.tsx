"use client";

import Link from "next/link";
import { ArrowUpRight, Play } from "lucide-react";
import { STATUS_META, runLabel } from "@/lib/status";
import { BOARD_STATUSES, type BoardStatus, type JobSummary } from "@/lib/types";

export function JobCard({
  job,
  onMove,
  onRun,
}: {
  job: JobSummary;
  onMove: (id: string, status: BoardStatus) => void;
  onRun: (id: string) => void;
}) {
  const active = runLabel(job.run_status, job.current_stage);
  const company = job.company ?? "Unparsed posting";
  return (
    <article
      aria-label={`${company} ${job.role ?? "application"}`}
      className="bg-card border-ink/20 group grid gap-4 border p-4 transition-transform duration-200 ease-out hover:-translate-y-0.5"
    >
      <div>
        <p className="eyebrow">{company}</p>
        <h3 className="mt-2 text-base leading-tight font-bold">
          {job.role ?? "Role pending parse"}
        </h3>
      </div>
      <div className="text-muted-ink flex items-center justify-between gap-3 text-xs">
        <span>
          {job.question_count}{" "}
          {job.question_count === 1 ? "question" : "questions"}
        </span>
        {active && (
          <span className="text-rust font-semibold" aria-live="polite">
            {active}
          </span>
        )}
      </div>
      <div className="border-ink/15 flex items-end justify-between gap-3 border-t pt-3">
        <label className="grid gap-1">
          <span className="sr-only">Move {company}</span>
          <select
            aria-label={`Move ${company}`}
            value={job.status}
            disabled={
              job.run_status === "queued" || job.run_status === "running"
            }
            onChange={(event) =>
              onMove(job.id, event.target.value as BoardStatus)
            }
            className="bg-transparent text-xs font-semibold"
          >
            {BOARD_STATUSES.map((status) => (
              <option key={status} value={status}>
                {STATUS_META[status].label}
              </option>
            ))}
          </select>
        </label>
        <div className="flex items-center gap-2">
          {job.status === "saved" && job.run_status === "idle" && (
            <button
              type="button"
              onClick={() => onRun(job.id)}
              className="hover:text-rust flex min-h-11 items-center gap-1 text-xs font-bold"
            >
              <Play className="size-3.5" aria-hidden="true" />
              Run pipeline
            </button>
          )}
          <Link
            href={`/jobs/${job.id}`}
            aria-label={`Open ${company} review`}
            className="hover:text-rust grid size-11 place-items-center"
          >
            <ArrowUpRight className="size-4" aria-hidden="true" />
          </Link>
        </div>
      </div>
    </article>
  );
}
