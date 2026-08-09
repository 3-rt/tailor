/**
 * Captures the README board still from synthetic data.
 *
 * The board is the first thing a reader sees, so the still has to come from the real UI rather
 * than a mockup, and it must never come from Basil's working database: those cards carry real
 * company names and real application material. Every job below is invented.
 *
 * Point it at a server already running this worktree. Next refuses a second dev server for the
 * same directory, so reuse whichever one is up. An optional second argument also writes the 390px
 * narrow view somewhere scratch, for the pre-recording layout check that is not committed:
 *
 *   npx tsx scripts/capture-readme-assets.ts http://127.0.0.1:3102 /tmp/board-390.png
 */

import { chromium, devices } from "@playwright/test";

import type { JobSummary } from "../src/lib/types";

const BASE = process.argv[2] ?? "http://127.0.0.1:3000";
const NARROW_OUT = process.argv[3];
const OUT = "../docs/assets/board.png";

function job(
  seq: number,
  fields: Omit<JobSummary, "id" | "created_at" | "updated_at" | "source_kind">,
): JobSummary {
  return {
    id: `${seq}`.repeat(8).slice(0, 8) + "-0000-4000-8000-000000000000",
    source_kind: "url",
    created_at: `2026-08-0${seq}T12:00:00Z`,
    updated_at: `2026-08-0${seq}T12:40:00Z`,
    ...fields,
  };
}

const JOBS: JobSummary[] = [
  job(1, {
    status: "saved",
    run_status: "idle",
    current_stage: null,
    source_value: "https://example.com/jobs/orbital-agent-engineer",
    company: "Orbital Systems",
    role: "Agent Engineer",
    question_count: 0,
  }),
  job(2, {
    status: "researched",
    run_status: "running",
    current_stage: "tailor",
    source_value: "https://example.com/jobs/northstar-platform",
    company: "Northstar",
    role: "Platform Engineer",
    question_count: 3,
  }),
  job(3, {
    status: "drafted",
    run_status: "completed",
    current_stage: null,
    source_value: "https://example.com/jobs/acme-senior-agent",
    company: "Acme",
    role: "Senior Agent Engineer",
    question_count: 4,
  }),
  job(4, {
    status: "in_review",
    run_status: "completed",
    current_stage: null,
    source_value: "https://example.com/jobs/cedar-staff",
    company: "Cedar Labs",
    role: "Staff Software Engineer",
    question_count: 2,
  }),
  job(5, {
    status: "ready",
    run_status: "completed",
    current_stage: null,
    source_value: "https://example.com/jobs/meridian-backend",
    company: "Meridian",
    role: "Backend Engineer",
    question_count: 3,
  }),
  job(6, {
    status: "submitted",
    run_status: "completed",
    current_stage: null,
    source_value: "https://example.com/jobs/harbor-infra",
    company: "Harbor",
    role: "Infrastructure Engineer",
    question_count: 5,
  }),
  job(7, {
    status: "replied",
    run_status: "completed",
    current_stage: null,
    source_value: "https://example.com/jobs/quarry-ml",
    company: "Quarry",
    role: "ML Engineer",
    question_count: 2,
  }),
];

async function main() {
  const browser = await chromium.launch();
  // 7 columns of `minmax(17rem, 1fr)` plus gaps need about 1980px before the board starts
  // scrolling sideways, so a narrower window would put a half-cut card in the still.
  const context = await browser.newContext({
    viewport: { width: 2100, height: 1000 },
    deviceScaleFactor: 2,
    colorScheme: "light",
  });
  const page = await context.newPage();
  await page.route("**/api/**", (route) => {
    if (new URL(route.request().url()).pathname.replace(/^\/api/, "") === "/jobs") {
      return route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(JOBS),
      });
    }
    return route.fulfill({ status: 200, contentType: "application/json", body: "[]" });
  });

  await page.goto(BASE);
  await page.getByRole("link", { name: /Acme/ }).waitFor();
  // Clip to the header and the board. A full-viewport shot would carry a band of empty page
  // below the cards that says nothing and shrinks everything else when the image is scaled.
  const board = page.locator("section[aria-label='Ready applications']");
  const box = await board.boundingBox();
  if (!box) throw new Error("board column not found");
  await page.screenshot({
    path: OUT,
    clip: { x: 0, y: 0, width: 2100, height: Math.ceil(box.y + box.height + 32) },
  });
  console.log(`wrote ${OUT}`);

  // Not committed: the 390px pass exists so the narrow layout gets looked at before recording.
  if (!NARROW_OUT) {
    await browser.close();
    return;
  }
  const mobile = await browser.newContext({
    ...devices["Pixel 7"],
    colorScheme: "light",
  });
  const narrow = await mobile.newPage();
  await narrow.route("**/api/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify(
        new URL(route.request().url()).pathname.endsWith("/jobs") ? JOBS : [],
      ),
    }),
  );
  await narrow.goto(BASE);
  await narrow.getByRole("link", { name: /Acme/ }).waitFor();
  await narrow.screenshot({ path: NARROW_OUT, fullPage: true });
  console.log(`wrote ${NARROW_OUT}`);

  await browser.close();
}

main();
