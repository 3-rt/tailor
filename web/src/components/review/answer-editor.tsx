"use client";

import { useEffect, useState } from "react";
import { Check, CheckCircle2, ChevronRight, Copy, RotateCcw } from "lucide-react";
import { AppliedMemories } from "@/components/review/applied-memories";
import { api } from "@/lib/api";
import type { Edit, Memory, ReviewDraft } from "@/lib/types";

function counts(text: string) {
  return {
    words: text.trim() ? text.trim().split(/\s+/).length : 0,
    characters: text.length,
  };
}

export function AnswerEditor({
  draft,
  onMemory,
}: {
  draft: ReviewDraft;
  onMemory: (memory: Memory) => void;
}) {
  // `before` is what the server last confirmed. Sending it back is what lets the API reject a save
  // written against text someone else already replaced.
  const [before, setBefore] = useState(draft.current_answer);
  const [answer, setAnswer] = useState(draft.current_answer);
  const [edit, setEdit] = useState<Edit | null>(draft.latest_edit);
  const [saving, setSaving] = useState(false);
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  // A question already answered collapses. Six open questions was the mess; the one being worked on
  // is the only one that needs to be tall.
  const [expanded, setExpanded] = useState(!draft.latest_edit);
  const measured = counts(answer);
  const overWords =
    draft.word_limit !== null && measured.words > draft.word_limit;
  const overChars =
    draft.char_limit !== null && measured.characters > draft.char_limit;
  const answered = Boolean(edit);
  const changed = answer !== draft.original_answer;

  useEffect(() => {
    if (!edit || !["pending", "processing"].includes(edit.memory_status)) return;
    const timer = window.setInterval(async () => {
      try {
        const current = await api<Edit>(`/edits/${edit.id}`);
        setEdit(current);
        if (current.memory) onMemory(current.memory);
      } catch {
        return;
      }
    }, 1_000);
    return () => window.clearInterval(timer);
  }, [edit, onMemory]);

  async function save() {
    setSaving(true);
    setError(null);
    try {
      const saved = await api<Edit>(`/drafts/${draft.id}/edits`, {
        method: "POST",
        body: JSON.stringify({
          before_text: before,
          after_text: answer,
        }),
      });
      setEdit(saved);
      setBefore(saved.after_text);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : String(caught));
    } finally {
      setSaving(false);
    }
  }

  async function copy() {
    try {
      await navigator.clipboard.writeText(answer);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setError("Could not copy. Select the text and copy manually.");
    }
  }

  async function retry() {
    if (!edit) return;
    await api(`/edits/${edit.id}/retry-memory`, { method: "POST" });
    setEdit({ ...edit, memory_status: "pending", memory_error: null });
  }

  return (
    <section
      aria-label={`Answer: ${draft.question}`}
      className="border-rule grid gap-4 border-t pt-5"
    >
      <button
        type="button"
        aria-expanded={expanded}
        onClick={() => setExpanded((open) => !open)}
        className="grid w-full grid-cols-[auto_1fr_auto] items-start gap-3 text-left"
      >
        <span className="mt-0.5">
          {answered ? (
            <CheckCircle2
              className="size-4 text-emerald-700"
              aria-label="Answered"
            />
          ) : (
            <ChevronRight
              className={`text-muted-ink size-4 transition-transform ${
                expanded ? "rotate-90" : ""
              }`}
              aria-hidden="true"
            />
          )}
        </span>
        <span className="text-base leading-6 font-bold">{draft.question}</span>
        <span className="text-muted-ink font-mono text-[0.68rem] whitespace-nowrap">
          Draft v{draft.version}
        </span>
      </button>

      {expanded && (
        <div className="grid gap-4 pl-7">
          <p
            className={`text-xs font-semibold ${
              overWords || overChars ? "text-destructive" : "text-muted-ink"
            }`}
            aria-live="polite"
          >
            {measured.words} words
            {draft.word_limit !== null ? ` / ${draft.word_limit} max` : ""}
            {" | "}
            {measured.characters} characters
            {draft.char_limit !== null ? ` / ${draft.char_limit} max` : ""}
          </p>

          {/* Warnings before the field, unconditionally. Everything else on this page is optional
              reading; a claim the library cannot support is not. */}
          {draft.unsupported_claims.length > 0 && (
            <aside className="border-destructive grid gap-2 border-l-2 pl-4">
              <p className="text-destructive text-xs font-bold">
                {draft.unsupported_claims.length} claim
                {draft.unsupported_claims.length === 1 ? "" : "s"} the library
                does not support
              </p>
              {draft.unsupported_claims.map((claim) => (
                <p key={claim} className="text-destructive text-xs leading-5">
                  {claim}
                </p>
              ))}
            </aside>
          )}

          {/* One field, pre-filled with the draft, edited in place. The previous two-column
              draft-versus-accepted layout served the system's need to compute an edit distance, not
              the writer's need to produce a sentence they would send. The diff is still computed;
              it just stopped being furniture. */}
          <label className="grid gap-2">
            <span className="eyebrow">Your answer</span>
            <textarea
              aria-label="Accepted answer"
              rows={12}
              value={answer}
              onChange={(event) => setAnswer(event.target.value)}
              className="bg-card border-rule w-full resize-y border p-4 text-sm leading-7"
            />
          </label>

          <div className="flex flex-wrap items-center gap-3">
            <button
              type="button"
              disabled={saving || answer === before || !answer.trim()}
              onClick={() => void save()}
              className="bg-ink text-paper hover:bg-rust min-h-11 px-5 text-sm font-bold disabled:opacity-40"
            >
              {saving ? "Saving" : "Save"}
            </button>
            {/* The actual next action: this text goes into someone else's web form. */}
            <button
              type="button"
              onClick={() => void copy()}
              className="border-rule hover:border-rust hover:text-rust flex min-h-11 items-center gap-2 border px-4 text-sm font-bold"
            >
              {copied ? (
                <Check className="size-4" aria-hidden="true" />
              ) : (
                <Copy className="size-4" aria-hidden="true" />
              )}
              {copied ? "Copied" : "Copy"}
            </button>
          </div>

          {error && (
            <p role="alert" className="text-destructive text-sm">
              {error}
            </p>
          )}

          {edit?.memory_status === "pending" ||
          edit?.memory_status === "processing" ? (
            <p className="text-rust text-xs font-bold" aria-live="polite">
              Learning from this edit
            </p>
          ) : null}
          {edit?.memory_status === "skipped" && (
            <p className="text-muted-ink text-xs">
              This edit was specific to this answer, so no reusable memory was
              stored.
            </p>
          )}
          {edit?.memory_status === "failed" && (
            <div className="grid gap-2">
              <p role="alert" className="text-destructive text-xs">
                Learning failed: {edit.memory_error}
              </p>
              <button
                type="button"
                onClick={() => void retry()}
                className="hover:text-rust flex min-h-11 w-fit items-center gap-2 text-xs font-bold"
              >
                <RotateCcw className="size-3.5" aria-hidden="true" />
                Retry learning
              </button>
            </div>
          )}

          {/* Attribution stays visible: which learned rules shaped this answer is the point of the
              memory loop, not incidental metadata. */}
          <AppliedMemories
            memories={draft.applied_memories}
            artifactKind="draft"
          />

          {changed && (
            <details className="border-rule rounded-sm border">
              <summary className="cursor-pointer px-3 py-2 text-xs font-bold">
                Show the original draft
              </summary>
              <p className="border-rule border-t px-3 py-3 text-sm leading-7 whitespace-pre-wrap">
                {draft.original_answer}
              </p>
            </details>
          )}

          {draft.citations.length > 0 && (
            <details className="border-rule rounded-sm border">
              <summary className="cursor-pointer px-3 py-2 text-xs font-bold">
                {draft.citations.length} cited claim
                {draft.citations.length === 1 ? "" : "s"}, each traced to a
                verified entry
              </summary>
              <div className="border-rule grid gap-3 border-t px-3 py-3">
                {draft.citations.map((citation) => (
                  <div
                    key={`${citation.entry_id}-${citation.claim}`}
                    className="text-xs leading-5"
                  >
                    <p className="flex items-center gap-2 font-bold">
                      <CheckCircle2
                        className="size-3.5 shrink-0 text-emerald-700"
                        aria-hidden="true"
                      />
                      Verified claim
                    </p>
                    <p className="mt-1">{citation.claim}</p>
                    <p className="text-muted-ink mt-1 font-mono break-words">
                      {citation.source_ref}
                    </p>
                  </div>
                ))}
              </div>
            </details>
          )}
        </div>
      )}
    </section>
  );
}
