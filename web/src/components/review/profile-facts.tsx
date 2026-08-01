"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ProfileFact } from "@/lib/types";

export function ProfileFacts() {
  const [facts, setFacts] = useState<ProfileFact[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    void api<ProfileFact[]>("/profile-facts", { signal: controller.signal })
      .then((loaded) => {
        if (controller.signal.aborted) return;
        setFacts(loaded);
        setError(null);
      })
      .catch((caught) => {
        if (controller.signal.aborted) return;
        setError(caught instanceof Error ? caught.message : String(caught));
      });
    return () => controller.abort();
  }, []);

  if (facts === null && error === null) return null;
  if (facts?.length === 0 && error === null) return null;
  return (
    <section aria-label="Standard form answers" className="grid gap-3">
      <header>
        <p className="eyebrow">Never generated</p>
        <h2 className="font-heading mt-2 text-3xl">Standard form answers</h2>
      </header>
      {error ? (
        <p
          role="alert"
          className="border-destructive text-destructive border-l-2 pl-4 text-sm leading-6"
        >
          Could not load standard form answers. {error}
        </p>
      ) : (
        <dl className="grid gap-2">
          {facts?.map((fact) => (
            <div
              key={fact.key}
              className="border-ink/15 grid gap-1 border-l pl-4"
            >
              <dt className="text-xs font-bold">{fact.label}</dt>
              <dd className="text-muted-ink text-sm leading-6">{fact.value}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  );
}
