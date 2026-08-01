import { Sparkles } from "lucide-react";
import type { Memory } from "@/lib/types";

export function AppliedMemories({
  memories,
  artifactKind,
}: {
  memories: Memory[];
  artifactKind: "draft" | "resume";
}) {
  if (memories.length === 0) return null;
  return (
    <aside
      aria-label={`Memories applied to this ${artifactKind}`}
      className="border-rust/40 bg-rust/5 grid gap-2 border-l-2 py-2 pl-4"
    >
      <p className="eyebrow flex items-center gap-2">
        <Sparkles className="size-3.5 shrink-0" aria-hidden="true" />
        Written under {memories.length}{" "}
        {memories.length === 1 ? "learned rule" : "learned rules"}
      </p>
      <ul className="grid gap-1">
        {memories.map((memory) => (
          <li key={memory.id} className="text-xs leading-5">
            {memory.content}
            {!memory.active && (
              <span className="text-muted-ink"> (since deactivated)</span>
            )}
          </li>
        ))}
      </ul>
    </aside>
  );
}
