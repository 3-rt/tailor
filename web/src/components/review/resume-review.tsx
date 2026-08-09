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
  const bulletEntryIds = [
    ...resume.plan.roles.flatMap((role) =>
      role.bullets.map((bullet) => bullet.entry_id),
    ),
    ...resume.plan.projects.flatMap((project) =>
      project.bullets.map((bullet) => bullet.entry_id),
    ),
  ];
  const sourceIds = new Set(bulletEntryIds);
  const sourceCount = sourceIds.size;
  const allVerified =
    sourceCount > 0 &&
    [...sourceIds].every((entryId) => resume.sources[entryId]?.verified === true);

  return (
    <section aria-label="Tailored resume" className="grid gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <p className="eyebrow">Version {resume.version}</p>
          <h2 className="font-heading mt-2 text-4xl font-bold">
            Tailored resume
          </h2>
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

      {/* The PDF is the artifact a human actually reads, and the one that gets submitted, so it is
          the primary view rather than a link in the corner. The bullet plan below is the machine's
          reasoning about that PDF; useful on demand, noise by default. */}
      {resume.pdf_available && (
        <iframe
          src={`/api/jobs/${jobId}/resume.pdf#toolbar=0&view=FitH`}
          title="Compiled resume PDF"
          className="border-rule h-[min(80vh,60rem)] w-full rounded-sm border bg-white"
        />
      )}

      <AppliedMemories
        memories={resume.applied_memories}
        artifactKind="resume"
      />

      <details className="border-rule rounded-sm border">
        <summary className="cursor-pointer px-4 py-3 text-sm font-bold">
          Bullet plan and why these bullets
        </summary>
        <div className="border-rule grid gap-8 border-t px-4 py-5">
          <p className="text-muted-ink max-w-4xl text-sm leading-7">
            {resume.plan.rationale}
          </p>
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
      </details>

      {/* Collapsed, not removed. Every bullet is still traceable to a verified library entry; the
          claim just does not need to occupy the page while reading. */}
      <details className="border-rule rounded-sm border">
        <summary className="cursor-pointer px-4 py-3 text-sm font-bold">
          {sourceCount} {sourceCount === 1 ? "source" : "sources"}
          {allVerified && sourceCount > 0 && ", all verified"}
        </summary>
        <div className="border-rule grid gap-3 border-t px-4 py-4">
          {[...sourceIds].map((id) => {
            const source = resume.sources[id];
            return source ? (
              <Evidence key={id} source={source} />
            ) : (
              <MissingEvidence key={id} entryId={id} />
            );
          })}
          {resume.plan.dropped.map((reason) => (
            <p key={reason} className="text-destructive text-xs leading-5">
              Dropped by validator: {reason}
            </p>
          ))}
        </div>
      </details>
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
      <ul className="mt-4 grid gap-3">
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
    <div className="border-rule border-t pt-3 text-xs first:border-t-0 first:pt-0">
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

function MissingEvidence({ entryId }: { entryId: string }) {
  return (
    <div className="border-rule border-t pt-3 text-xs first:border-t-0 first:pt-0">
      <p className="flex items-center gap-2 font-bold">
        <CheckCircle2
          className="text-destructive size-3.5 shrink-0"
          aria-hidden="true"
        />
        Missing source
      </p>
      <p className="text-muted-ink mt-1 font-mono leading-5 break-words">
        Missing source {entryId}
      </p>
    </div>
  );
}
