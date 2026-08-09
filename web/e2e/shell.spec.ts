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
  // The value tracks --paper, retuned from warm cream to a neutral near-white on 2026-08-08.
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
      approved: pixel("#fbfbfa"),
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

// The ALB target group decides whether a web task stays in service based on this route alone, so it
// has to answer without the API, the database, or Redis being reachable. No mockApi call here on
// purpose: if this ever starts depending on a fetch, the test fails rather than the deployment.
test("serves a dependency-free liveness response for the load balancer", async ({
  request,
}) => {
  const response = await request.get("/health");

  expect(response.status()).toBe(200);
  expect(await response.json()).toEqual({ status: "ok" });
  expect(response.headers()["cache-control"]).toBe("no-store");
});
