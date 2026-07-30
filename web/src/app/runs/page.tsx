"use client";

import { useEffect, useRef, useState } from "react";
import { Button } from "@/components/ui/button";

type RunEvent = {
  id: number;
  type: string;
  node: string | null;
  data: Record<string, unknown>;
  input_tokens: number | null;
  output_tokens: number | null;
  duration_ms: number | null;
};

type Citation = { claim: string; entry_id: string; source_ref: string };

type DraftOut = {
  id: string;
  question: string;
  answer: string;
  citations: Citation[];
  unsupported_claims: string[];
  over_limit: boolean;
};

type Artifacts = {
  resume: {
    rationale: string | null;
    dropped: string[];
    pdf_available: boolean;
    compile_error: string | null;
  } | null;
  drafts: DraftOut[];
};

const TERMINAL = new Set(["run.finished", "run.failed"]);

export default function RunsPage() {
  const [source, setSource] = useState("");
  const [jobId, setJobId] = useState<string | null>(null);
  const [events, setEvents] = useState<RunEvent[]>([]);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [artifacts, setArtifacts] = useState<Artifacts | null>(null);
  const sourceRef = useRef<EventSource | null>(null);

  // Without this the server keeps polling the database until its deadline after the user navigates away.
  useEffect(() => () => sourceRef.current?.close(), []);

  async function start() {
    setError(null);
    setEvents([]);
    setArtifacts(null);
    setRunning(true);
    sourceRef.current?.close();

    try {
      const created = await fetch("/api/jobs", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ source }),
      });
      if (!created.ok) throw new Error(`create failed: ${created.status}`);
      const job = await created.json();
      setJobId(job.id);

      const queued = await fetch(`/api/jobs/${job.id}/run`, { method: "POST" });
      if (!queued.ok) throw new Error(`run failed: ${queued.status}`);

      const stream = new EventSource(`/api/jobs/${job.id}/events/stream`);
      sourceRef.current = stream;
      stream.onmessage = (message) => {
        const event = JSON.parse(message.data) as RunEvent;
        if (event.type === "stream.timeout") {
          stream.close();
          setRunning(false);
          setError("stopped watching after 15 minutes; the run may still be executing");
          return;
        }
        setEvents((prev) => [...prev, event]);
        if (TERMINAL.has(event.type)) {
          stream.close();
          setRunning(false);
          fetch(`/api/jobs/${job.id}/artifacts`)
            .then((r) => (r.ok ? r.json() : null))
            .then(setArtifacts)
            .catch(() => setArtifacts(null));
        }
      };
      stream.onerror = () => {
        stream.close();
        setRunning(false);
        setError("stream disconnected");
      };
    } catch (err) {
      setRunning(false);
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  return (
    // w-full is load-bearing: body is a column flex container, and mx-auto alone overrides the
    // default stretch, leaving this shrink-to-fit instead of filling max-w-3xl.
    <main className="mx-auto flex w-full max-w-3xl flex-col gap-6 p-8">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">Run a job</h1>
        <p className="text-muted-foreground mt-1 text-sm">
          Paste a job URL or the full posting text.
        </p>
      </div>

      <textarea
        value={source}
        onChange={(e) => setSource(e.target.value)}
        rows={8}
        placeholder="https://boards.example/jobs/1 or paste the posting"
        className="border-input bg-background focus-visible:ring-ring w-full resize-y rounded-md border p-3 font-mono text-sm focus-visible:ring-2 focus-visible:outline-none"
      />

      <div className="flex items-center gap-3">
        <Button onClick={start} disabled={running || !source.trim()}>
          {running ? "Running..." : "Run pipeline"}
        </Button>
        {jobId && <span className="text-muted-foreground font-mono text-xs">{jobId}</span>}
      </div>

      {error && <p className="text-sm text-red-600">{error}</p>}

      <ol className="flex flex-col gap-2">
        {events.map((event) => (
          <li key={event.id} className="flex items-baseline gap-3 rounded-md border p-3 text-sm">
            <span className="font-mono text-xs tabular-nums opacity-60">{event.id}</span>
            <span className="font-medium">{event.type}</span>
            {event.node && <span className="text-muted-foreground">{event.node}</span>}
            {event.duration_ms !== null && (
              <span className="text-muted-foreground ml-auto tabular-nums">{event.duration_ms} ms</span>
            )}
            {event.input_tokens !== null && (
              <span className="text-muted-foreground tabular-nums">
                {event.input_tokens} in / {event.output_tokens} out
              </span>
            )}
          </li>
        ))}
      </ol>

      {artifacts?.resume && (
        <section className="flex flex-col gap-2 rounded-md border p-4">
          <h2 className="font-medium">Tailored resume</h2>
          {artifacts.resume.rationale && (
            <p className="text-muted-foreground text-sm">{artifacts.resume.rationale}</p>
          )}
          {artifacts.resume.pdf_available && jobId ? (
            <a
              className="text-sm underline"
              href={`/api/jobs/${jobId}/resume.pdf`}
              target="_blank"
              rel="noreferrer"
            >
              Open the compiled PDF
            </a>
          ) : (
            <p className="text-sm text-amber-600">
              Compile failed, the .tex and the bullet plan were kept:{" "}
              {artifacts.resume.compile_error}
            </p>
          )}
          {artifacts.resume.dropped.length > 0 && (
            <ul className="text-muted-foreground list-disc pl-5 text-xs">
              {artifacts.resume.dropped.map((reason) => (
                <li key={reason}>Dropped: {reason}</li>
              ))}
            </ul>
          )}
        </section>
      )}

      {artifacts?.drafts.map((draft) => (
        <section key={draft.id} className="flex flex-col gap-2 rounded-md border p-4">
          <h2 className="font-medium">{draft.question}</h2>
          <p className="text-sm whitespace-pre-wrap">{draft.answer}</p>
          {draft.over_limit && (
            <p className="text-sm text-amber-600">Over the stated limit.</p>
          )}
          <ul className="text-muted-foreground list-disc pl-5 text-xs">
            {draft.citations.map((c) => (
              <li key={`${c.entry_id}-${c.claim}`}>
                {c.claim} <span className="font-mono">{c.source_ref}</span>
              </li>
            ))}
          </ul>
          {draft.unsupported_claims.length > 0 && (
            <ul className="list-disc pl-5 text-xs text-red-600">
              {draft.unsupported_claims.map((claim) => (
                <li key={claim}>Unsourced: {claim}</li>
              ))}
            </ul>
          )}
        </section>
      ))}
    </main>
  );
}
