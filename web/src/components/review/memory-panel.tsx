"use client";

import { X } from "lucide-react";
import type { Memory } from "@/lib/types";

const TYPE_LABEL = {
  voice_rule: "Voice rule",
  fact: "Fact correction",
  preference: "Preference",
};

export function MemoryPanel({
  memories,
  onDeactivate,
}: {
  memories: Memory[];
  onDeactivate: (id: string) => Promise<void>;
}) {
  return (
    <aside aria-labelledby="memory-title" className="grid content-start gap-5">
      <header>
        <p className="eyebrow">Learning ledger</p>
        <h2 id="memory-title" className="font-heading mt-2 text-4xl">
          What Tailor remembers
        </h2>
        <p className="text-muted-ink mt-3 text-sm leading-6">
          Active memories are retrieved into every future resume and answer.
          Deactivate one and the next run stops seeing it.
        </p>
      </header>
      {memories.length === 0 ? (
        <p className="border-ink/20 text-muted-ink border-l pl-4 text-sm leading-6">
          Save an answer edit to teach the first reusable preference.
        </p>
      ) : (
        <div className="grid gap-3">
          {memories.map((memory) => (
            <article
              key={memory.id}
              aria-label={`Memory: ${memory.content}`}
              className="bg-card border-ink/20 grid gap-3 border p-4"
            >
              <div className="flex items-start justify-between gap-4">
                <div>
                  <p className="eyebrow">{TYPE_LABEL[memory.type]}</p>
                  <p className="mt-2 text-sm leading-6">{memory.content}</p>
                </div>
                <button
                  type="button"
                  aria-label="Deactivate memory"
                  onClick={() => void onDeactivate(memory.id)}
                  className="text-muted-ink hover:text-destructive grid size-11 shrink-0 place-items-center"
                >
                  <X className="size-4" aria-hidden="true" />
                </button>
              </div>
              <p className="text-muted-ink font-mono text-[0.68rem]">
                Scope: {memory.scope}
              </p>
            </article>
          ))}
        </div>
      )}
    </aside>
  );
}
