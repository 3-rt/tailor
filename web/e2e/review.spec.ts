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
