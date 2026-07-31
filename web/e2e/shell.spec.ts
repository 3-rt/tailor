import { expect, test } from "@playwright/test";
import { mockApi } from "./mock-api";

test("renders the application workbench shell", async ({ page }) => {
  await mockApi(page);
  await page.goto("/");

  await expect(page.getByRole("banner")).toContainText("Tailor");
  await expect(page.getByRole("navigation")).toContainText("Pipeline");
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(
    "Application pipeline",
  );

  // Chromium round-trips whichever color space a value was authored in, so comparing serialized
  // strings would test the serializer. Rasterizing both colors compares what actually gets painted.
  const paper = await page.evaluate(() => {
    const canvas = document.createElement("canvas");
    canvas.width = 1;
    canvas.height = 1;
    const context = canvas.getContext("2d")!;
    const pixel = (color: string) => {
      context.clearRect(0, 0, 1, 1);
      context.fillStyle = color;
      context.fillRect(0, 0, 1, 1);
      return Array.from(context.getImageData(0, 0, 1, 1).data).join(",");
    };
    return {
      approved: pixel("oklch(0.958 0.014 82)"),
      token: pixel(
        getComputedStyle(document.documentElement)
          .getPropertyValue("--paper")
          .trim(),
      ),
      background: pixel(getComputedStyle(document.body).backgroundColor),
    };
  });
  expect(paper.token).toBe(paper.approved);
  expect(paper.background).toBe(paper.approved);
});
