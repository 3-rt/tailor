import { CheckCircle2, ExternalLink, FileCode2 } from "lucide-react";
import { AppliedMemories } from "@/components/review/applied-memories";
import type { ReviewPayload, SourceEvidence } from "@/lib/types";

type Resume = NonNullable<ReviewPayload["resume"]>;

export function ResumeReview({
  jobId,
  resume,
}: {
  jobId: string;
  resume: Resume;
}) {
  return (
    <section aria-label="Tailored resume" className="grid gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Version {resume.version}</p>
          <h2 className="font-heading mt-2 text-4xl">Tailored resume</h2>
        </div>
        <div className="flex gap-4 text-sm font-bold">
          {resume.pdf_available && (
            <a
              href={`/api/jobs/${jobId}/resume.pdf`}
              target="_blank"
              rel="noreferrer"
              className="hover:text-rust flex min-h-11 items-center gap-2"
            >
              Open PDF
              <ExternalLink className="size-4" aria-hidden="true" />
            </a>
          )}
          {resume.tex_available && (
            <a
              href={`/api/jobs/${jobId}/resume.tex`}
              className="hover:text-rust flex min-h-11 items-center gap-2"
            >
              Download .tex
              <FileCode2 className="size-4" aria-hidden="true" />
            </a>
          )}
        </div>
      </header>

      {resume.compile_error && (
        <p
          role="alert"
          className="border-destructive text-destructive border-l-2 pl-4 text-sm"
        >
          PDF compilation failed. The bullet plan and .tex are still available:{" "}
          {resume.compile_error}
        </p>
      )}

      <p className="border-ink/20 max-w-4xl border-l pl-4 text-sm leading-7">
        {resume.plan.rationale}
      </p>
      <AppliedMemories
        memories={resume.applied_memories}
        artifactKind="resume"
      />

      <div className="grid gap-8 xl:grid-cols-[minmax(0,1fr)_minmax(22rem,0.55fr)]">
        <div className="grid content-start gap-8">
          {resume.plan.roles.map((role) => (
            <PlanSection
              key={`${role.org}-${role.title}`}
              title={`${role.title}, ${role.org}`}
              meta={`${role.location} | ${role.dates}`}
              bullets={role.bullets}
              sources={resume.sources}
            />
          ))}
          {resume.plan.projects.map((project) => (
            <PlanSection
              key={project.name}
              title={project.name}
              meta={`${project.stack} | ${project.dates}`}
              bullets={project.bullets}
              sources={resume.sources}
            />
          ))}
          <div>
            <p className="eyebrow mb-3">Skills</p>
            <ul className="grid gap-2 text-sm">
              {resume.plan.skills.map((line) => (
                <li key={line}>{line}</li>
              ))}
            </ul>
          </div>
        </div>
        <aside className="border-ink/20 grid content-start gap-3 border-l pl-4">
          <p className="eyebrow">Grounding notes</p>
          {Object.entries(resume.sources).map(([id, source]) => (
            <Evidence key={id} source={source} />
          ))}
          {resume.plan.dropped.map((reason) => (
            <p key={reason} className="text-destructive text-xs leading-5">
              Dropped by validator: {reason}
            </p>
          ))}
        </aside>
      </div>
    </section>
  );
}

function PlanSection({
  title,
  meta,
  bullets,
  sources,
}: {
  title: string;
  meta: string;
  bullets: Array<{ text: string; entry_id: string }>;
  sources: Record<string, SourceEvidence>;
}) {
  return (
    <section>
      <h3 className="text-base font-bold">{title}</h3>
      <p className="text-muted-ink mt-1 text-xs">{meta}</p>
      <ul className="mt-4 grid gap-4">
        {bullets.map((bullet) => {
          const source = sources[bullet.entry_id];
          return (
            <li
              key={`${bullet.entry_id}-${bullet.text}`}
              className="grid gap-2 text-sm leading-6"
            >
              <span>{bullet.text}</span>
              <span className="text-muted-ink font-mono text-[0.68rem] break-words">
                {source?.source_ref ?? `Missing source ${bullet.entry_id}`}
              </span>
            </li>
          );
        })}
      </ul>
    </section>
  );
}

function Evidence({ source }: { source: SourceEvidence }) {
  return (
    <div className="border-ink/15 border-t pt-3 text-xs">
      <p className="flex items-center gap-2 font-bold">
        <CheckCircle2
          className={
            source.verified
              ? "size-3.5 shrink-0 text-emerald-700"
              : "text-destructive size-3.5 shrink-0"
          }
          aria-hidden="true"
        />
        {source.verified ? "Verified source" : "Unverified source"}
      </p>
      <p className="text-muted-ink mt-1 font-mono leading-5 break-words">
        {source.source_ref}
      </p>
    </div>
  );
}
