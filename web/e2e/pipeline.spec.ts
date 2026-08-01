import { expect, test } from "@playwright/test";
import { mockApi } from "./mock-api";

test.beforeEach(async ({ page }) => {
  await mockApi(page);
  await page.goto("/");
});

test("groups jobs into all seven board stages", async ({ page }) => {
  for (const label of [
    "Saved",
    "Researched",
    "Drafted",
    "In review",
    "Ready",
    "Submitted",
    "Replied",
  ]) {
    await expect(page.getByRole("heading", { name: label })).toBeVisible();
  }
  await expect(page.getByRole("link", { name: /Acme/ })).toBeVisible();
  await expect(page.getByText("Tailoring resume")).toBeVisible();
});

test("creates a saved application and explicitly starts it", async ({
  page,
}) => {
  await page.getByRole("button", { name: "Add application" }).click();
  await page
    .getByLabel("Job URL or posting text")
    .fill("Staff Engineer at Cedar");
  await page.getByRole("button", { name: "Save application" }).click();

  const card = page.getByRole("article", { name: /Cedar/ });
  await expect(card).toBeVisible();
  await card.getByRole("button", { name: "Run pipeline" }).click();
  await expect(card).toContainText("Queued");
});

test("moves a card with the accessible status control", async ({ page }) => {
  const card = page.getByRole("article", { name: /Acme/ });
  await card.getByLabel("Move Acme").selectOption("in_review");

  await expect(
    page.getByRole("region", { name: "In review applications" }),
  ).toContainText("Acme");
});

test("mobile uses one status filter instead of seven squeezed columns", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.reload();

  await expect(page.getByLabel("Filter applications by status")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Drafted" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Replied applications" }),
  ).toBeHidden();
});

test("tells the reader the board scrolls when columns overflow", async ({
  page,
}) => {
  await page.setViewportSize({ width: 1280, height: 900 });
  await expect(page.getByTestId("board-scroll-hint")).toBeVisible();

  await page.setViewportSize({ width: 2400, height: 900 });
  await expect(page.getByTestId("board-scroll-hint")).toBeHidden();
});
