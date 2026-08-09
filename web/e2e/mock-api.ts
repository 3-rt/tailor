import type { Page, Route } from "@playwright/test";
import type {
  Edit,
  JobSummary,
  Memory,
  ProfileFact,
  ReviewPayload,
} from "../src/lib/types";

export const JOB_ID = "11111111-1111-1111-1111-111111111111";

export const JOBS: JobSummary[] = [
  {
    id: JOB_ID,
    status: "drafted",
    run_status: "completed",
    current_stage: null,
    source_kind: "text",
    source_value: "Senior Agent Engineer at Acme",
    company: "Acme",
    role: "Senior Agent Engineer",
    question_count: 2,
    created_at: "2026-07-31T12:00:00Z",
    updated_at: "2026-07-31T12:15:00Z",
  },
  {
    id: "22222222-2222-2222-2222-222222222222",
    status: "researched",
    run_status: "running",
    current_stage: "tailor",
    source_kind: "url",
    source_value: "https://example.com/job",
    company: "Northstar",
    role: "Platform Engineer",
    question_count: 0,
    created_at: "2026-07-31T11:00:00Z",
    updated_at: "2026-07-31T12:10:00Z",
  },
];

export const MEMORIES: Memory[] = [
  {
    id: "33333333-3333-3333-3333-333333333333",
    type: "voice_rule",
    scope: "global",
    content: "Prefer direct openings.",
    active: true,
    created_at: "2026-07-31T12:20:00Z",
  },
];

export const PROFILE_FACTS: ProfileFact[] = [
  {
    key: "work_authorization",
    label: "Work authorization",
    value: "US citizen",
    updated_at: "2026-07-31T00:00:00Z",
  },
];

export const REVIEW: ReviewPayload = {
  job: JOBS[0],
  parsed: {
    company: "Acme",
    role: "Senior Agent Engineer",
    location: "Toronto",
    requirements: ["Python", "LangGraph"],
    questions: [
      { text: "Why us?", word_limit: 100, char_limit: null },
      { text: "What did you build?", word_limit: null, char_limit: 600 },
    ],
  },
  brief: {
    summary: "Acme builds reliable agent infrastructure.",
    product: "A recoverable agent runtime.",
    funding: null,
    stack: ["Python", "Postgres"],
    recent_news: [],
    sources: ["https://example.com/acme"],
  },
  resume: {
    id: "44444444-4444-4444-4444-444444444444",
    version: 2,
    plan: {
      rationale: "Lattice is the closest systems match.",
      roles: [],
      projects: [
        {
          name: "Lattice",
          stack: "TypeScript, Node.js",
          dates: "2026",
          link: null,
          bullets: [
            {
              text: "Built an agent orchestration runtime.",
              entry_id: "55555555-5555-5555-5555-555555555555",
            },
            {
              text: "Flagged an unsupported detail for review.",
              entry_id: "66666666-6666-6666-6666-666666666666",
            },
          ],
        },
      ],
      skills: ["Languages: Python, TypeScript"],
      dropped: [],
    },
    pdf_available: true,
    tex_available: true,
    compile_error: null,
    sources: {
      "55555555-5555-5555-5555-555555555555": {
        source_ref: "master.md#projects-lattice",
        title: "Lattice",
        verified: true,
      },
    },
    applied_memories: [MEMORIES[0]],
  },
  drafts: [
    {
      id: "66666666-6666-6666-6666-666666666666",
      version: 2,
      question: "Why us?",
      word_limit: 100,
      char_limit: null,
      original_answer: "I enjoy building agent systems.",
      current_answer: "I enjoy building agent systems.",
      citations: [
        {
          claim: "building agent systems",
          entry_id: "55555555-5555-5555-5555-555555555555",
          source_ref: "master.md#projects-lattice",
        },
      ],
      unsupported_claims: [],
      over_limit: false,
      latest_edit: null,
      applied_memories: [MEMORIES[0]],
    },
  ],
};

const PENDING_EDIT: Edit = {
  id: "88888888-8888-8888-8888-888888888888",
  before_text: "I enjoy building agent systems.",
  after_text: "I build reliable agent systems end to end.",
  edit_distance: 23,
  memory_status: "pending",
  memory_error: null,
  memory: null,
  created_at: "2026-07-31T12:30:00Z",
};

const LEARNED_MEMORY: Memory = {
  id: "99999999-9999-9999-9999-999999999999",
  type: "preference",
  scope: "global",
  content: "Emphasize end-to-end ownership.",
  active: true,
  created_at: "2026-07-31T12:30:05Z",
};

function json(route: Route, body: unknown, status = 200) {
  return route.fulfill({
    status,
    contentType: "application/json",
    body: JSON.stringify(body),
  });
}

export async function mockApi(
  page: Page,
  options: { profileFactsError?: string } = {},
) {
  // Each test gets its own copy, so a mutation in one spec cannot leak into the next.
  let jobs = structuredClone(JOBS);
  let review = structuredClone(REVIEW);
  let memories = structuredClone(MEMORIES);

  await page.route("**/api/**", async (route) => {
    const request = route.request();
    const url = new URL(request.url());
    const path = url.pathname.replace(/^\/api/, "");
    if (path === "/jobs" && request.method() === "GET") {
      return json(route, jobs);
    }
    if (path === "/jobs" && request.method() === "POST") {
      const source = JSON.parse(request.postData() ?? "{}").source as string;
      const created: JobSummary = {
        ...JOBS[0],
        id: "77777777-7777-7777-7777-777777777777",
        status: "saved",
        run_status: "idle",
        source_value: source,
        company: "Cedar",
        role: "Staff Engineer",
        question_count: 0,
      };
      jobs = [created, ...jobs];
      return json(route, { ...created, duplicate_of: null }, 201);
    }
    if (path.endsWith("/run") && request.method() === "POST") {
      const id = path.split("/")[2];
      jobs = jobs.map((job) =>
        job.id === id ? { ...job, run_status: "queued" as const } : job,
      );
      return json(route, { id, queued: true }, 202);
    }
    if (path === `/jobs/${JOB_ID}/brief` && request.method() === "PATCH") {
      const brief = JSON.parse(request.postData() ?? "{}");
      review = { ...review, brief };
      return json(route, brief);
    }
    if (path === `/jobs/${JOB_ID}/rerun` && request.method() === "POST") {
      const stage = JSON.parse(request.postData() ?? "{}").stage;
      review = {
        ...review,
        job: {
          ...review.job,
          run_status: "queued",
          current_stage: null,
        },
      };
      return json(
        route,
        { id: JOB_ID, queued: true, stage, invalidated: [stage] },
        202,
      );
    }
    if (path.endsWith("/status") && request.method() === "PATCH") {
      const id = path.split("/")[2];
      const status = JSON.parse(request.postData() ?? "{}").status;
      jobs = jobs.map((job) => (job.id === id ? { ...job, status } : job));
      if (id === JOB_ID) {
        review = { ...review, job: { ...review.job, status } };
        return json(route, review.job);
      }
      return json(
        route,
        jobs.find((job) => job.id === id),
      );
    }
    if (path === `/jobs/${JOB_ID}/review`) {
      return json(route, review);
    }
    if (
      path === "/drafts/66666666-6666-6666-6666-666666666666/edits" &&
      request.method() === "POST"
    ) {
      return json(route, PENDING_EDIT, 201);
    }
    if (path === `/edits/${PENDING_EDIT.id}` && request.method() === "GET") {
      // Standing in for the worker: the first poll after the save finds the extraction complete.
      if (!memories.some((memory) => memory.id === LEARNED_MEMORY.id)) {
        memories = [LEARNED_MEMORY, ...memories];
      }
      return json(route, {
        ...PENDING_EDIT,
        memory_status: "complete",
        memory: LEARNED_MEMORY,
      });
    }
    if (path === "/memories" && request.method() === "GET") {
      return json(route, memories);
    }
    if (path === "/profile-facts" && request.method() === "GET") {
      if (options.profileFactsError) {
        return json(route, { detail: options.profileFactsError }, 503);
      }
      return json(route, PROFILE_FACTS);
    }
    if (path.startsWith("/memories/") && request.method() === "DELETE") {
      const id = path.split("/")[2];
      memories = memories.filter((memory) => memory.id !== id);
      return route.fulfill({ status: 204, body: "" });
    }
    return json(route, { detail: `unmocked ${request.method()} ${path}` }, 500);
  });
}
