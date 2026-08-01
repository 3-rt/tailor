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
  await expect(page.getByRole("link", { name: "example.com" })).toHaveAttribute(
    "href",
    "https://example.com/acme",
  );
  await expect(
    page.getByText("Lattice is the closest systems match."),
  ).toBeVisible();
  await expect(
    page.getByText("master.md#projects-lattice").first(),
  ).toBeVisible();
  await expect(page.getByText("Verified source")).toBeVisible();
  await expect(page.getByRole("link", { name: "Open PDF" })).toHaveAttribute(
    "href",
    `/api/jobs/${JOB_ID}/resume.pdf`,
  );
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
  await editor.getByRole("button", { name: "Save accepted answer" }).click();

  await expect(editor).toContainText("Learning from this edit");
  await expect(page.getByText("Emphasize end-to-end ownership.")).toBeVisible();
  await expect(editor).toContainText("Edit distance");
});

test("shows citations and unsupported claims beside the generated answer", async ({
  page,
}) => {
  const editor = page.getByRole("region", { name: "Answer: Why us?" });
  await expect(editor).toContainText("master.md#projects-lattice");
  await expect(editor).toContainText("Verified claim");
});

test("shows which learned rules produced an answer", async ({ page }) => {
  await expect(
    page.getByLabel("Memories applied to this draft").first(),
  ).toContainText("Written under 1 learned rule");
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
