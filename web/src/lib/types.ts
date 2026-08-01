export const BOARD_STATUSES = [
  "saved",
  "researched",
  "drafted",
  "in_review",
  "ready",
  "submitted",
  "replied",
] as const;

export type BoardStatus = (typeof BOARD_STATUSES)[number];
export type RunStatus = "idle" | "queued" | "running" | "completed" | "failed";
export type Stage = "ingest" | "research" | "tailor" | "draft";
export type MemoryType = "voice_rule" | "fact" | "preference";
export type MemoryStatus =
  | "pending"
  | "processing"
  | "complete"
  | "skipped"
  | "failed";

export type JobSummary = {
  id: string;
  status: BoardStatus;
  run_status: RunStatus;
  current_stage: Stage | null;
  source_kind: "url" | "text";
  source_value: string;
  company: string | null;
  role: string | null;
  question_count: number;
  created_at: string;
  updated_at: string;
};

export type Citation = {
  claim: string;
  entry_id: string;
  source_ref: string;
};

export type SourceEvidence = {
  source_ref: string;
  title: string;
  verified: boolean;
};

export type Memory = {
  id: string;
  type: MemoryType;
  scope: string;
  content: string;
  active: boolean;
  created_at: string;
};

export type ProfileFact = {
  key: string;
  label: string;
  value: string;
  updated_at: string;
};

export type Edit = {
  id: string;
  before_text: string;
  after_text: string;
  edit_distance: number;
  memory_status: MemoryStatus;
  memory_error: string | null;
  memory: Memory | null;
  created_at: string;
};

export type ResearchBrief = {
  summary: string;
  product: string | null;
  funding: string | null;
  stack: string[];
  recent_news: string[];
  sources: string[];
};

export type PlannedBullet = {
  text: string;
  entry_id: string;
};

export type PlannedRole = {
  title: string;
  org: string;
  location: string;
  dates: string;
  bullets: PlannedBullet[];
};

export type PlannedProject = {
  name: string;
  stack: string;
  dates: string;
  link: string | null;
  bullets: PlannedBullet[];
};

export type BulletPlan = {
  rationale: string;
  roles: PlannedRole[];
  projects: PlannedProject[];
  skills: string[];
  dropped: string[];
};

export type ReviewDraft = {
  id: string;
  version: number;
  question: string;
  word_limit: number | null;
  char_limit: number | null;
  original_answer: string;
  current_answer: string;
  citations: Citation[];
  unsupported_claims: string[];
  over_limit: boolean;
  latest_edit: Edit | null;
  applied_memories: Memory[];
};

export type ReviewPayload = {
  job: JobSummary;
  parsed: {
    company: string;
    role: string;
    location: string | null;
    requirements: string[];
    questions: Array<{
      text: string;
      word_limit: number | null;
      char_limit: number | null;
    }>;
  } | null;
  brief: ResearchBrief | null;
  resume: {
    id: string;
    version: number;
    plan: BulletPlan;
    pdf_available: boolean;
    tex_available: boolean;
    compile_error: string | null;
    sources: Record<string, SourceEvidence>;
    applied_memories: Memory[];
  } | null;
  drafts: ReviewDraft[];
};
