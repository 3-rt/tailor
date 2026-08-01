"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import type { ProfileFact } from "@/lib/types";

export function ProfileFacts() {
  const [facts, setFacts] = useState<ProfileFact[] | null>(null);

  useEffect(() => {
    void api<ProfileFact[]>("/profile-facts")
      .then(setFacts)
      .catch(() => setFacts([]));
  }, []);

  if (facts === null || facts.length === 0) return null;
  return (
    <section aria-label="Standard form answers" className="grid gap-3">
      <header>
        <p className="eyebrow">Never generated</p>
        <h2 className="font-heading mt-2 text-3xl">Standard form answers</h2>
      </header>
      <dl className="grid gap-2">
        {facts.map((fact) => (
          <div key={fact.key} className="border-ink/15 grid gap-1 border-l pl-4">
            <dt className="text-xs font-bold">{fact.label}</dt>
            <dd className="text-muted-ink text-sm leading-6">{fact.value}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}
