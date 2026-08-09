"use client";

import { useState } from "react";
import { ExternalLink } from "lucide-react";
import type { ResearchBrief } from "@/lib/types";

function host(url: string) {
  try {
    return new URL(url).hostname.replace(/^www\./, "");
  } catch {
    return url;
  }
}

export function ResearchBriefView({
  brief,
  onSave,
}: {
  brief: ResearchBrief;
  onSave: (brief: ResearchBrief) => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(brief);
  const [saving, setSaving] = useState(false);

  async function save() {
    setSaving(true);
    try {
      await onSave(draft);
      setEditing(false);
    } finally {
      setSaving(false);
    }
  }

  return (
    <section aria-labelledby="research-title" className="grid gap-5">
      <header className="flex items-baseline justify-between gap-4">
        <div>
          <p className="eyebrow">Company file</p>
          <h2 id="research-title" className="font-heading mt-2 text-4xl">
            Research brief
          </h2>
        </div>
        <button
          type="button"
          onClick={() => setEditing((value) => !value)}
          className="hover:text-rust min-h-11 text-sm font-bold"
        >
          {editing ? "Cancel edit" : "Edit research"}
        </button>
      </header>

      {editing ? (
        <div className="grid gap-4">
          <label className="grid gap-2">
            <span className="eyebrow">Summary</span>
            <textarea
              aria-label="Research summary"
              rows={7}
              value={draft.summary}
              onChange={(event) =>
                setDraft({ ...draft, summary: event.target.value })
              }
              className="bg-card border-rule w-full border p-3 text-sm leading-6"
            />
          </label>
          {(["product", "funding"] as const).map((field) => (
            <label key={field} className="grid gap-2">
              <span className="eyebrow">{field}</span>
              <textarea
                aria-label={
                  field === "product" ? "Product research" : "Funding research"
                }
                rows={3}
                value={draft[field] ?? ""}
                onChange={(event) =>
                  setDraft({
                    ...draft,
                    [field]: event.target.value || null,
                  })
                }
                className="bg-card border-rule w-full border p-3 text-sm leading-6"
              />
            </label>
          ))}
          <label className="grid gap-2">
            <span className="eyebrow">Stack, one item per line</span>
            <textarea
              aria-label="Company stack"
              rows={4}
              value={draft.stack.join("\n")}
              onChange={(event) =>
                setDraft({
                  ...draft,
                  stack: event.target.value
                    .split("\n")
                    .map((item) => item.trim())
                    .filter(Boolean),
                })
              }
              className="bg-card border-rule w-full border p-3 text-sm"
            />
          </label>
          <button
            type="button"
            disabled={saving || !draft.summary.trim()}
            onClick={() => void save()}
            className="bg-ink text-paper hover:bg-rust min-h-11 w-fit px-5 text-sm font-bold"
          >
            {saving ? "Saving" : "Save research"}
          </button>
        </div>
      ) : (
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(16rem,0.5fr)]">
          {/* content-start stops these rows from distributing down a row stretched by a long
              source list, which otherwise opens dead gaps between the paragraphs. */}
          <div className="grid content-start gap-5 text-sm leading-7">
            <p>{brief.summary}</p>
            {brief.product && (
              <div>
                <p className="eyebrow mb-2">Product</p>
                <p>{brief.product}</p>
              </div>
            )}
            {brief.funding && (
              <div>
                <p className="eyebrow mb-2">Funding</p>
                <p>{brief.funding}</p>
              </div>
            )}
          </div>
          <aside className="border-ink/20 grid content-start gap-5 border-l pl-4">
            <div>
              <p className="eyebrow mb-2">Observed stack</p>
              <p className="text-sm">{brief.stack.join(", ") || "Not found"}</p>
            </div>
            {/* Collapsed: one link per source at 44px touch height made this list taller than the
                brief itself, pushing the tailored resume off screen. */}
            {brief.sources.length > 0 && (
              <details>
                <summary className="eyebrow cursor-pointer">
                  {brief.sources.length} source
                  {brief.sources.length === 1 ? "" : "s"}
                </summary>
                <ul className="mt-2 grid gap-2 text-xs">
                  {brief.sources.map((source) => (
                    <li key={source}>
                      <a
                        href={source}
                        target="_blank"
                        rel="noreferrer"
                        className="hover:text-rust flex min-h-11 items-center gap-2 underline underline-offset-4"
                      >
                        {host(source)}
                        <ExternalLink className="size-3" aria-hidden="true" />
                      </a>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </aside>
        </div>
      )}
    </section>
  );
}
