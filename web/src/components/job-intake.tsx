"use client";

import { useState } from "react";
import { Plus, X } from "lucide-react";
import { api } from "@/lib/api";
import type { JobSummary } from "@/lib/types";

export function JobIntake({
  onCreated,
}: {
  onCreated: (job: JobSummary) => void;
}) {
  const [open, setOpen] = useState(false);
  const [source, setSource] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const job = await api<JobSummary & { duplicate_of: string | null }>(
        "/jobs",
        {
          method: "POST",
          body: JSON.stringify({ source }),
        },
      );
      onCreated(job);
      setSource("");
      setOpen(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="border-ink/20 border-y py-4">
      {!open ? (
        <button
          type="button"
          onClick={() => setOpen(true)}
          className="hover:text-rust flex min-h-11 items-center gap-2 text-sm font-bold"
        >
          <Plus className="size-4" aria-hidden="true" />
          Add application
        </button>
      ) : (
        <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_auto] lg:items-end">
          <label className="grid gap-2">
            <span className="eyebrow">Job URL or posting text</span>
            <textarea
              aria-label="Job URL or posting text"
              value={source}
              onChange={(event) => setSource(event.target.value)}
              rows={5}
              autoFocus
              placeholder="Paste a URL or the full posting"
              className="bg-card border-rule min-h-32 w-full resize-y border p-3 text-sm"
            />
          </label>
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={save}
              disabled={saving || !source.trim()}
              className="bg-ink text-paper hover:bg-rust min-h-11 px-5 text-sm font-bold disabled:opacity-40"
            >
              {saving ? "Saving" : "Save application"}
            </button>
            <button
              type="button"
              onClick={() => setOpen(false)}
              className="text-muted-ink hover:text-ink flex min-h-11 items-center gap-2 text-sm"
            >
              <X className="size-4" aria-hidden="true" />
              Cancel
            </button>
          </div>
          {error && (
            <p role="alert" className="text-destructive text-sm lg:col-span-2">
              {error}
            </p>
          )}
        </div>
      )}
    </section>
  );
}
