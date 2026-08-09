import { expect, test } from "@playwright/test";
import { JOB_ID, mockApi } from "./mock-api";

test.beforeEach(async ({ page }) => {
  await mockApi(page);
  await page.goto(`/jobs/${JOB_ID}`);
});

test("reviews the brief, resume plan, and evidence in one dossier", async ({
  page,
}) => {
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Senior Agent Engineer",
  );
  await expect(
    page.getByText("Acme builds reliable agent infrastructure."),
  ).toBeVisible();
  // Provenance is one disclosure away rather than inline. Basil's review of the deployed UI was
  // that always-on citations buried the content he was trying to read, so the requirement changed
  // from "evidence is visible" to "evidence is reachable without leaving the page".
  await expect(page.getByRole("link", { name: "Open PDF" })).toHaveAttribute(
    "href",
    `/api/jobs/${JOB_ID}/resume.pdf`,
  );
  await expect(page.getByTitle("Compiled resume PDF")).toBeVisible();

  const plan = page
    .getByRole("group")
    .filter({ hasText: "Bullet plan and why these bullets" })
    .first();
  await plan.getByText("Bullet plan and why these bullets").click();
  await expect(
    page.getByText("Lattice is the closest systems match."),
  ).toBeVisible();
  await expect(page.getByText("master.md#projects-lattice").first()).toBeVisible();
  await expect(
    plan.getByText("Missing source 66666666-6666-6666-6666-666666666666"),
  ).toBeVisible();

  const sources = page
    .getByRole("group")
    .filter({ hasText: "2 sources" })
    .first();
  await expect(sources).toBeVisible();
  await expect(sources).not.toContainText("all verified");
  await expect(sources.getByText("master.md#projects-lattice")).toBeHidden();
  await sources.getByText("2 sources").click();
  await expect(page.getByText("Verified source").first()).toBeVisible();
  await expect(sources.getByText("master.md#projects-lattice")).toBeVisible();
  await expect(
    sources.getByText("Missing source 66666666-6666-6666-6666-666666666666"),
  ).toBeVisible();
});

test("shows curated standard form answers apart from generated drafts", async ({
  page,
}) => {
  const answers = page.getByRole("region", { name: "Standard form answers" });
  await expect(answers).toContainText("Never generated");
  await expect(answers).toContainText("Work authorization");
  await expect(answers).toContainText("US citizen");
});

test("edits the structured research brief without hiding its sources", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Edit research" }).click();
  await page
    .getByLabel("Research summary")
    .fill("Acme builds recoverable agent infrastructure.");
  await page.getByRole("button", { name: "Save research" }).click();

  await expect(
    page.getByText("Acme builds recoverable agent infrastructure."),
  ).toBeVisible();

  // Sources are collapsed now, not gone. Editing the brief must not lose them, which is what this
  // test has always been guarding; only the disclosure changed.
  const briefSources = page.getByRole("group").filter({ hasText: "source" }).first();
  await briefSources.getByText(/^\d+ sources?$/).click();
  await expect(page.getByRole("link", { name: "example.com" })).toBeVisible();
});

test("requires an inline confirmation before a dependent rerun", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Rerun research" }).click();
  await expect(
    page.getByText(/replaces the research, resume, and answers/i),
  ).toBeVisible();
  await page.getByRole("button", { name: "Confirm research rerun" }).click();

  await expect(page.getByText("Queued")).toBeVisible();
});

test("detail layout remains usable on a narrow screen", async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();

  await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Pipeline stages" }),
  ).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Tailored resume" }),
  ).toBeVisible();
  await expect(page.locator("body")).not.toHaveCSS("overflow-x", "scroll");
});

test("saves an answer edit and shows the extracted memory", async ({ page }) => {
  const editor = page.getByRole("region", { name: "Answer: Why us?" });
  await editor
    .getByLabel("Accepted answer")
    .fill("I build reliable agent systems end to end.");
  await expect(editor).toContainText("8 words");
  await editor.getByRole("button", { name: "Save" }).click();

  await expect(editor).toContainText("Learning from this edit");
  await expect(page.getByText("Emphasize end-to-end ownership.")).toBeVisible();
  // The edit distance is still recorded server-side and still drives the figure; it is deliberately
  // no longer shown, because it is an eval metric and means nothing to someone writing an answer.
  await expect(editor).not.toContainText("Edit distance");
});

test("offers a copy button, since the answer's destination is another site's form", async ({
  page,
}) => {
  const editor = page.getByRole("region", { name: "Answer: Why us?" });
  await expect(editor.getByRole("button", { name: "Copy" })).toBeVisible();
});

test("keeps citations one disclosure away and flagged claims always visible", async ({
  page,
}) => {
  const editor = page.getByRole("region", { name: "Answer: Why us?" });

  // toContainText alone would pass on a closed <details>, since the text is still in the DOM.
  // Visibility is the assertion that actually distinguishes collapsed from shown.
  await expect(editor.getByText("Verified claim").first()).toBeHidden();
  await editor.getByText(/cited claims?, each traced/).click();
  await expect(editor.getByText("Verified claim").first()).toBeVisible();
  await expect(editor).toContainText("master.md#projects-lattice");
});

test("shows which learned rules produced an answer", async ({ page }) => {
  await expect(
    page.getByLabel("Memories applied to this draft").first(),
  ).toContainText("Written under 1 learned rule");
});

test("labels learned rules applied to the resume", async ({ page }) => {
  await expect(page.getByLabel("Memories applied to this resume")).toContainText(
    "Written under 1 learned rule",
  );
});

test("keeps a visible accessible error when profile facts fail", async ({
  page,
}) => {
  await page.unroute("**/api/**");
  await mockApi(page, { profileFactsError: "Profile facts unavailable" });
  await page.reload();

  const facts = page.getByRole("region", { name: "Standard form answers" });
  await expect(facts.getByRole("alert")).toContainText("Profile facts unavailable");
});

test("aborts the profile facts request when the panel unmounts", async ({
  page,
}) => {
  let requestStarted = false;
  let requestAborted = false;
  await page.exposeFunction("recordProfileFactsStart", () => {
    requestStarted = true;
  });
  await page.exposeFunction("recordProfileFactsAbort", () => {
    requestAborted = true;
  });
  await page.addInitScript(() => {
    const originalFetch = window.fetch.bind(window);
    window.fetch = (input, init) => {
      const url =
        typeof input === "string"
          ? input
          : input instanceof Request
            ? input.url
            : input.toString();
      if (!url.includes("/api/profile-facts")) {
        return originalFetch(input, init);
      }
      void (
        window as typeof window & {
          recordProfileFactsStart: () => Promise<void>;
        }
      ).recordProfileFactsStart();
      return new Promise((_resolve, reject) => {
        init?.signal?.addEventListener(
          "abort",
          () => {
            void (
              window as typeof window & {
                recordProfileFactsAbort: () => Promise<void>;
              }
            ).recordProfileFactsAbort();
            reject(new DOMException("Aborted", "AbortError"));
          },
          { once: true },
        );
      });
    };
  });

  await page.reload();
  await expect.poll(() => requestStarted).toBe(true);
  await page.goto("/");
  await expect.poll(() => requestAborted).toBe(true);
});

test("deactivates a learned memory without deleting the accepted edit", async ({
  page,
}) => {
  const memory = page.getByRole("article", {
    name: "Memory: Prefer direct openings.",
  });
  await memory.getByRole("button", { name: "Deactivate memory" }).click();

  await expect(memory).toBeHidden();
  await expect(page.getByLabel("Accepted answer")).toHaveValue(
    "I enjoy building agent systems.",
  );
});
